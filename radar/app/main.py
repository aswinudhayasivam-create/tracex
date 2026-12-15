"""Trace X — ring radar API.

The whole app is a single process with the bank built in memory at startup, so a
deploy is one container and there is nothing to migrate. Everything the console
shows comes from here.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.engine import AS_OF, Bank, detect_rings, member_roles

STATIC_DIR = "app/static"

app = FastAPI(title="Trace X", version="1.0.0", description="Find the ring, not just the account.")

_state: dict[str, Any] = {}
_lock = threading.Lock()


def _boot() -> None:
    bank = Bank()
    rings = detect_rings(bank)
    by_id = {r.ring_id: r for r in rings}
    _state["bank"] = bank
    _state["rings"] = rings
    _state["by_id"] = by_id
    _state["roles"] = {r.ring_id: member_roles(bank, r) for r in rings}
    _state["takedowns"] = []
    _state["audit"] = []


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
        "moved_per_pass": round(moved, 2),
        "first_seen": first.isoformat(),
        "last_seen": last.isoformat(),
        "feeder_accounts": len(victims),
    }


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "dataset": "synthetic", "rings": len(_state.get("rings", []))}


@app.get("/api/rings")
def list_rings() -> dict:
    rings = _state["rings"]
    return {
        "as_of": AS_OF.isoformat(),
        "count": len(rings),
        "rings": [_ring_summary(r) for r in rings],
        "takedowns": _state["takedowns"],
    }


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
        plan["status"] = "approved" if action == "approve" else "rejected"
        plan["decided_by"] = payload.actor
        plan["decided_at"] = datetime.now(timezone.utc).isoformat()
        plan["decision_note"] = payload.note.strip()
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
            {"label": "More than ten lakh moved around the circle", "points": 10},
            {"label": "Five or more accounts in the circle", "points": 8},
            {"label": "Hops are round numbers", "points": 7},
        ],
        "tiers": [
            {"floor": 70, "label": "Freeze now"},
            {"floor": 50, "label": "Escalate to fraud cell"},
            {"floor": 30, "label": "Watch"},
            {"floor": 0, "label": "No action"},
        ],
    }


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(f"{STATIC_DIR}/index.html")
