"""Trace X — ring radar API.

The whole app is a single process with the bank built in memory at startup, so a
deploy is one container and there is nothing to migrate. Everything the console
shows comes from here.
"""

from __future__ import annotations

import hmac
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import chain
from app.engine import AS_OF, Bank, detect_rings, member_roles

STATIC_DIR = "app/static"
DATA_DIR = "data"

# Writing to the chain spends the host's test ETH, so it needs a code that only
# the supervisor holds. Set both of these on the host, never in the repo.
SUPERVISOR_CODE = (os.environ.get("TRACEX_SUPERVISOR_CODE") or "").strip()

# Wallets whose anchors we accept as ours. Anyone can write a payload in our
# format, so a matching hash from an unknown wallet proves nothing.
KNOWN_SIGNERS = {
    a.strip().lower()
    for a in os.environ.get(
        "TRACEX_SIGNERS", "0xDF8f4616dE4cD19515F5897BB526d948508E68b0"
    ).split(",") if a.strip()
}

# Render runs in UTC; the console speaks IST.
IST = timezone(timedelta(hours=5, minutes=30))

app = FastAPI(title="Trace X", version="1.0.0", description="Find the ring, not just the account.")

_state: dict[str, Any] = {}
_lock = threading.RLock()


def _detect() -> None:
    """Run detection over the in-memory bank and stamp the moment it actually ran."""
    bank = _state["bank"]
    rings = detect_rings(bank)
    _state["rings"] = rings
    _state["by_id"] = {r.ring_id: r for r in rings}
    _state["roles"] = {r.ring_id: member_roles(bank, r) for r in rings}
    _state["scanned_at"] = datetime.now(IST).isoformat()


def _boot() -> None:
    _state["bank"] = Bank()
    _state["takedowns"] = []
    _state["audit"] = []
    _state["anchors"] = _load_anchors()
    _detect()


@app.on_event("startup")
def _startup() -> None:
    _boot()


def _audit(actor: str, action: str, ring_id: str, detail: str) -> None:
    _state["audit"].insert(0, {
        "id": len(_state["audit"]) + 1,
        "ts": datetime.now(timezone.utc).isoformat(),
        "actor": actor,
        "action": action,
        "ring_id": ring_id,
        "detail": detail,
    })


def _ring_summary(ring) -> dict:
    bank = _state["bank"]
    moved = sum(h[2] for h in ring.hops)
    first = min(h[3] for h in ring.hops)
    last = max(h[3] for h in ring.hops)
    outside = set(ring.members)
    victims = {
        t.source
        for t in bank.transfers
        if t.target in outside and t.source not in outside and t.amount >= 25000
    }
    return {
        "ring_id": ring.ring_id,
        "score": ring.score,
        "tier": ring.tier,
        "tier_label": ring.tier_label,
        "member_count": len(ring.members),
        "repeats": ring.repeats,
        "moved_per_pass": round(moved, 2),      # every hop added up
        "largest_hop": round(max(h[2] for h in ring.hops), 2),
        "first_seen": first.isoformat(),
        "last_seen": last.isoformat(),
        "feeder_accounts": len(victims),
    }


# ------------------------------------------------------------------ anchoring
def _load_anchors() -> dict[str, list[dict]]:
    """Anchors already on the chain, newest first. Seeded from data/anchors.json."""
    path = os.path.join(DATA_DIR, "anchors.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, ValueError):
        return {}
    return {ring_id: list(records) for ring_id, records in stored.items() if records}


def _dossier(ring_id: str, plan: dict) -> dict:
    """Version 2 of the dossier: the ring, its transfers, and the decision on it."""
    ring = _state["by_id"][ring_id]
    members = _state["roles"][ring_id]
    summary = _ring_summary(ring)
    bank = _state["bank"]
    inside = set(ring.members)
    moves = [t for t in bank.transfers if t.source in inside and t.target in inside]
    minutes = int((ring.hops[-1][3] - ring.hops[0][3]).total_seconds() // 60)
    return {
        "product": "Trace X ring radar",
        "version": 2,
        "dossier_id": ring_id,
        "generated_at": datetime.now(chain.IST).isoformat(timespec="seconds"),
        "dataset": f"generated synthetic bank, {len(bank.accounts)} accounts, "
                   f"{len(bank.transfers)} transfers",
        "ring": {
            "accounts": len(members),
            "accounts_detail": [
                {
                    "id": m["account_id"],
                    "role": m["role"],
                    "ring_in": round(m["ring_in"]),
                    "ring_out": round(m["ring_out"]),
                    "call": m["action_label"].lower(),
                }
                for m in members
            ],
            "passes": summary["repeats"],
            "minutes_per_pass": minutes,
            "first_transfer": min(t.ts for t in moves).isoformat(),
            "last_transfer": max(t.ts for t in moves).isoformat(),
            "largest_transfer_inr": round(max(t.amount for t in moves)),
            "sum_of_hops_per_pass_inr": round(summary["moved_per_pass"]),
            "transfers": [
                {"from": t.source, "to": t.target, "inr": round(t.amount), "at": t.ts.isoformat()}
                for t in moves
            ],
            "score": round(summary["score"]),
            "tier": summary["tier_label"].lower(),
            "checks_fired": [
                {"check": c["label"].lower(), "points": c["points"]}
                for c in ring.checks if c["fired"]
            ],
            "checks_missed": [
                {"check": c["label"].lower(), "points": c["points"]}
                for c in ring.checks if not c["fired"]
            ],
        },
        "decision": {
            "status": plan["status"],
            "legal_basis": plan["legal_basis"],
            "proposed_by": plan["requested_by"],
            "proposed_at": plan["requested_at"],
            "decided_by": plan["decided_by"],
            "decided_at": plan["decided_at"],
        },
    }


def _dossier_text(dossier: dict) -> str:
    """The exact bytes that get hashed and published."""
    return json.dumps(dossier, indent=2, ensure_ascii=False) + "\n"


def _held_dossier(record: dict) -> str | None:
    if record.get("dossier_text"):
        return record["dossier_text"]
    name = record.get("dossier_file")
    if not name:
        return None
    try:
        with open(os.path.join(DATA_DIR, name), encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


@app.get("/api/anchor")
def anchor_config() -> dict:
    return {
        "chain": chain.CHAIN_NAME,
        "chain_id": chain.CHAIN_ID,
        "explorer": chain.EXPLORER,
        "signer_configured": chain.signer_configured(),
    }


@app.get("/api/rings/{ring_id}/anchor")
def ring_anchors(ring_id: str) -> dict:
    records = [
        {k: v for k, v in record.items() if k not in ("dossier_text", "dossier_file")}
        for record in _state["anchors"].get(ring_id, [])
    ]
    return {"ring_id": ring_id, "anchors": records}


@app.get("/api/rings/{ring_id}/dossier")
def download_dossier(ring_id: str, tx: str | None = None) -> Response:
    """The exact bytes that were hashed, so the copy outlives this server."""
    records = _state["anchors"].get(ring_id, [])
    if tx is not None:
        record = next((r for r in records if r.get("tx_hash") == tx), None)
        if record is None:
            raise HTTPException(status_code=404, detail=f"No anchor on file for {ring_id} with transaction {tx}")
    else:
        record = records[0] if records else None
    held = _held_dossier(record) if record else None
    if held is None:
        raise HTTPException(status_code=404, detail=f"No anchored dossier on file for {ring_id}")
    name = f"{ring_id}-{record['digest'][:12]}.json"
    return Response(held.encode("utf-8"), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


class AnchorRequest(BaseModel):
    code: str = Field(default="", max_length=200)


def _check_code(code: str) -> None:
    if not SUPERVISOR_CODE:
        raise HTTPException(status_code=403, detail="Writing is off: no supervisor code is set on this host.")
    if not hmac.compare_digest(code.strip().encode(), SUPERVISOR_CODE.encode()):
        raise HTTPException(status_code=403, detail="That supervisor code is not right.")


def _anchor_now(ring_id: str, how: str, plan: dict) -> dict:
    """Build the dossier, hash it and write the hash. Never raises: the reason lands in the record."""
    text = _dossier_text(_dossier(ring_id, plan))
    digest = chain.digest_of(text)
    payload = chain.payload_for(ring_id, digest)
    record = {
        "ring_id": ring_id,
        "digest": digest,
        "payload": payload,
        "how": how,
        "at": datetime.now(chain.IST).isoformat(timespec="seconds"),
        "tx_hash": None,
        "status": "unsigned",
        "dossier_text": text,
    }
    if not chain.signer_configured():
        return record
    try:
        sent = chain.send_anchor(payload)
    except chain.ChainError as exc:
        record["status"] = "failed"
        record["error"] = str(exc)
        return record
    record.update(
        tx_hash=sent["tx_hash"],
        from_address=sent["from"],
        explorer=sent["explorer"],
        status="anchored",
    )
    _state["anchors"].setdefault(ring_id, []).insert(0, record)
    _audit("system", "dossier.anchored", ring_id,
           f"dossier {digest[:16]} written to {sent['tx_hash'][:18]}")
    return record


@app.post("/api/rings/{ring_id}/anchor")
def anchor_ring(ring_id: str, payload: AnchorRequest | None = None) -> dict:
    """Write the hash of a signed-off dossier to the chain. Once per plan."""
    if ring_id not in _state["by_id"]:
        raise HTTPException(status_code=404, detail=f"Ring {ring_id} is not in the radar")
    _check_code(payload.code if payload else "")
    with _lock:
        plan = next((t for t in _state["takedowns"] if t["ring_id"] == ring_id), None)
        if plan is None or plan["status"] != "approved":
            raise HTTPException(status_code=409, detail="Only a signed-off plan can be anchored.")
        if (plan.get("anchor") or {}).get("status") == "anchored":
            raise HTTPException(status_code=409, detail="This plan is already anchored.")
        record = _anchor_now(ring_id, "written by the console", plan)
        plan["anchor"] = {k: v for k, v in record.items() if k != "dossier_text"}
    if record["status"] == "anchored":
        return {"status": "anchored", "anchor": {k: v for k, v in record.items() if k != "dossier_text"}}
    if record["status"] == "failed":
        return {"status": "failed", "error": record.get("error", "unknown error"),
                "prepared": {"ring_id": ring_id, "digest": record["digest"], "payload": record["payload"]}}
    return {"status": "unsigned",
            "prepared": {"ring_id": ring_id, "digest": record["digest"], "payload": record["payload"]}}


def _judge(onchain: dict, parsed: dict, local: str, ring_id: str | None) -> dict:
    """A matching hash is not enough: right wallet, right ring, and a mined success."""
    trusted = set(KNOWN_SIGNERS)
    sender = (onchain.get("from") or "").lower()
    if local != parsed["digest"]:
        return {"match": False, "reason": "The file does not hash to what the transaction carries."}
    if sender not in trusted:
        return {"match": False, "reason": "The hash matches, but this wallet is not a known Trace X signer."}
    if ring_id and parsed["ring_id"] != ring_id:
        return {"match": False, "reason": f"The transaction is for {parsed['ring_id']}, not {ring_id}."}
    if onchain["status"] is None:
        return {"match": None, "reason": "The transaction is not in a block yet. Try again shortly."}
    if onchain["status"] != "success":
        return {"match": False, "reason": "The transaction failed on the chain."}
    return {"match": True, "reason": "The file is unchanged since a known signer anchored it."}


@app.get("/api/rings/{ring_id}/anchor/verify")
def verify_ring_anchor(ring_id: str, tx: str | None = None) -> dict:
    """Read the transaction back and check it against the copy we hold."""
    records = _state["anchors"].get(ring_id, [])
    if tx:
        record = next((r for r in records if r.get("tx_hash") == tx), None)
        if record is None:
            raise HTTPException(
                status_code=404,
                detail=f"No anchor on file for {ring_id} with transaction {tx}",
            )
    else:
        record = records[0] if records else None
    if record is None:
        raise HTTPException(status_code=404, detail=f"No anchor on file for {ring_id}")
    held = _held_dossier(record)
    if held is None:
        raise HTTPException(status_code=500, detail="The dossier this anchor points at is not on this host")
    try:
        onchain = chain.read_tx(record["tx_hash"])
        parsed = chain.parse_payload(onchain["payload"])
    except chain.ChainError as exc:
        return {"checked": True, "match": None, "error": str(exc), "tx_hash": record["tx_hash"]}
    local = chain.digest_of(held)
    return {
        "checked": True,
        **_judge(onchain, parsed, local, ring_id),
        "onchain_digest": parsed["digest"],
        "local_digest": local,
        "block": onchain["block"],
        "chain_status": onchain["status"],
        "from": onchain["from"],
        "stamped_at": parsed["stamped_at"],
        "tx_hash": record["tx_hash"],
        "explorer": onchain["explorer"],
    }


class VerifyRequest(BaseModel):
    tx_hash: str = Field(min_length=10, max_length=80)
    dossier: str = Field(min_length=2, max_length=200_000)


@app.post("/api/verify")
def verify_copy(payload: VerifyRequest) -> dict:
    """Anyone holding a copy of a dossier can check it against a transaction."""
    try:
        onchain = chain.read_tx(payload.tx_hash.strip())
        parsed = chain.parse_payload(onchain["payload"])
    except chain.ChainError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    local = chain.digest_of(payload.dossier)
    try:
        named = json.loads(payload.dossier).get("dossier_id")
    except (ValueError, AttributeError):
        named = None
    return {
        **_judge(onchain, parsed, local, named),
        "onchain_digest": parsed["digest"],
        "local_digest": local,
        "tx_hash": payload.tx_hash.strip(),
        "block": onchain["block"],
        "from": onchain["from"],
        "explorer": onchain["explorer"],
    }


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "dataset": "synthetic", "rings": len(_state.get("rings", []))}


@app.get("/api/rings")
def list_rings() -> dict:
    rings = _state["rings"]
    return {
        "as_of": AS_OF.isoformat(),
        "scanned_at": _state.get("scanned_at"),
        "count": len(rings),
        "rings": [_ring_summary(r) for r in rings],
        "takedowns": _state["takedowns"],
    }


@app.post("/api/rescan")
def rescan() -> dict:
    """Re-run detection now and return the fresh radar with its new scan time."""
    with _lock:
        _detect()
    return list_rings()


@app.get("/api/rings/{ring_id}")
def ring_detail(ring_id: str) -> dict:
    ring = _state["by_id"].get(ring_id)
    if ring is None:
        raise HTTPException(status_code=404, detail=f"Ring {ring_id} is not in the radar")
    bank = _state["bank"]
    members = _state["roles"][ring_id]
    hops = [
        {
            "source": src,
            "target": dst,
            "amount": amount,
            "ts": ts.isoformat(),
            "source_holder": bank.accounts[src].holder,
            "target_holder": bank.accounts[dst].holder,
        }
        for src, dst, amount, ts in ring.hops
    ]
    fired = [c for c in ring.checks if c["fired"]]
    missed = [c for c in ring.checks if not c["fired"]]
    return {
        "summary": _ring_summary(ring),
        "hops": hops,
        "members": members,
        "checks": {"fired": fired, "missed": missed},
        "total_moved": round(sum(h[2] for h in ring.hops) * ring.repeats, 2),
        "max_possible": sum(c["points"] for c in ring.checks),
        "takedown": next((t for t in _state["takedowns"] if t["ring_id"] == ring_id), None),
    }


class TakedownRequest(BaseModel):
    legal_basis: str = Field(min_length=1, max_length=300)
    note: str = Field(default="", max_length=500)
    actor: str = Field(default="analyst", max_length=40)


class ApprovalRequest(BaseModel):
    note: str = Field(default="", max_length=500)
    code: str = Field(default="", max_length=200)
    actor: str = Field(default="supervisor", max_length=40)


@app.post("/api/rings/{ring_id}/takedown")
def propose_takedown(ring_id: str, payload: TakedownRequest) -> dict:
    with _lock:
        ring = _state["by_id"].get(ring_id)
        if ring is None:
            raise HTTPException(status_code=404, detail=f"Ring {ring_id} is not in the radar")
        if any(t["ring_id"] == ring_id for t in _state["takedowns"]):
            raise HTTPException(
                status_code=400,
                detail=f"A takedown plan for {ring_id} is already on file.",
            )
        members = _state["roles"][ring_id]
        holds = [m for m in members if m["needs_approval"]]
        plan = {
            "id": len(_state["takedowns"]) + 1,
            "ring_id": ring_id,
            "status": "pending_approval",
            "legal_basis": payload.legal_basis.strip(),
            "note": payload.note.strip(),
            "requested_by": payload.actor,
            "requested_at": datetime.now(timezone.utc).isoformat(),
            "decided_by": None,
            "decided_at": None,
            "holds": len(holds),
            "accounts": len(members),
        }
        _state["takedowns"].insert(0, plan)
        _audit(payload.actor, "takedown.proposed", ring_id,
               f"plan for {len(members)} accounts, {len(holds)} holds, legal basis recorded")
        return plan


def _decide(ring_id: str, action: str, payload: ApprovalRequest) -> dict:
    with _lock:
        plan = next((t for t in _state["takedowns"] if t["ring_id"] == ring_id), None)
        if plan is None:
            raise HTTPException(status_code=404, detail=f"No takedown plan on file for {ring_id}")
        if plan["status"] != "pending_approval":
            raise HTTPException(
                status_code=400,
                detail=f"The plan for {ring_id} is already {plan['status'].replace('_', ' ')}.",
            )
        if (plan["requested_by"] or "").lower() == (payload.actor or "").lower():
            raise HTTPException(
                status_code=400,
                detail="The person who proposed a plan cannot sign it off. Switch to a supervisor.",
            )
        # A wrong code stops here, before anything is decided. No code at all is
        # fine for the public demo: the plan is approved and nothing is written.
        if action == "approve" and payload.code.strip():
            _check_code(payload.code)
        plan["status"] = "approved" if action == "approve" else "rejected"
        plan["decided_by"] = payload.actor
        plan["decided_at"] = datetime.now(timezone.utc).isoformat()
        plan["decision_note"] = payload.note.strip()
        if plan["status"] == "approved" and payload.code.strip():
            anchored = _anchor_now(ring_id, "written by the console on supervisor sign-off", plan)
            plan["anchor"] = {k: v for k, v in anchored.items() if k != "dossier_text"}
        _audit(payload.actor, f"takedown.{plan['status']}", ring_id,
               f"{action} recorded by {payload.actor}")
        return plan


@app.post("/api/rings/{ring_id}/approve")
def approve(ring_id: str, payload: ApprovalRequest) -> dict:
    return _decide(ring_id, "approve", payload)


@app.post("/api/rings/{ring_id}/reject")
def reject(ring_id: str, payload: ApprovalRequest) -> dict:
    return _decide(ring_id, "reject", payload)


@app.get("/api/audit")
def audit() -> dict:
    return {"count": len(_state["audit"]), "entries": _state["audit"][:50]}


@app.get("/api/method")
def method() -> dict:
    rings = _state["rings"]
    bank = _state["bank"]
    return {
        "accounts": len(bank.accounts),
        "transfers": len(bank.transfers),
        "rings": len(rings),
        "window": {"start": bank.transfers[0].ts.isoformat(), "end": AS_OF.isoformat()},
        "edge_floor": 25000,
        "max_cycle": 9,
        "checks": [
            {"label": "The circle closes inside a day", "points": 20},
            {"label": "Members pass on almost everything they receive", "points": 18},
            {"label": "Most members opened in the last four months", "points": 15},
            {"label": "The same circle runs three times or more", "points": 12},
            {"label": "Each hop is smaller than the one before", "points": 10},
            {"label": "The hops add up to more than ten lakh", "points": 10},
            {"label": "Five or more accounts in the circle", "points": 8},
            {"label": "Hops are round numbers", "points": 7},
        ],
        "tiers": [
            {"floor": 70, "label": "Freeze now"},
            {"floor": 50, "label": "Escalate to fraud cell"},
            {"floor": 30, "label": "Watch"},
            {"floor": 0, "label": "No action"},
        ],
        "freeze_needs": {
            "rule": "A score of 70 or more freezes only if at least one check about the accounts or the money also fired. Shape alone escalates.",
            "checks": ["Most members opened in the last four months", "Hops are round numbers"],
            "otherwise": "Escalate: shape only, nothing corroborates it",
        },
    }


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(f"{STATIC_DIR}/index.html")

