"""Tests for the ring radar's repairs.

    pip install pytest httpx
    python -m pytest tests          (from the radar/ folder)

Nothing here touches the network or writes to a chain.
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import main as app_main
from app.engine import (AS_OF, PASS_WINDOW, Account, Bank, Transfer, detect_rings,
                        ordered_passes)

IST = timezone(timedelta(hours=5, minutes=30))
T0 = datetime(2026, 11, 12, 10, 0, tzinfo=IST)


def account(ident: str) -> Account:
    return Account(id=ident, holder="Holder " + ident, kind="individual",
                   bank="Meridian Bank", city="Chennai", opened_days_ago=40)


def transfer(source: str, target: str, minutes: float, amount: float = 100000.0) -> Transfer:
    return Transfer(source=source, target=target, amount=amount,
                    ts=T0 + timedelta(minutes=minutes))


@pytest.fixture()
def client():
    app_main._boot()          # the startup event does not fire under TestClient
    return TestClient(app_main.app)


# --------------------------------------------------------------- the ring rule
def test_demo_bank_still_scores_the_same():
    rings = detect_rings(Bank())
    assert [(r.ring_id, r.score) for r in rings] == [("RX-01", 83), ("RX-02", 77), ("RX-03", 66)]


def test_backwards_loop_is_not_a_ring():
    """Four accounts whose transfers only close the circle if time is ignored."""
    bank = Bank.__new__(Bank)
    bank.accounts = {a: account(a) for a in ["A", "B", "C", "D"]}
    bank.transfers = [
        transfer("A", "B", 0), transfer("B", "C", 10), transfer("C", "D", 20),
        transfer("D", "A", 30),
        # second round, but each hop happens before the one it must follow
        transfer("A", "B", 200), transfer("B", "C", 150), transfer("C", "D", 100),
        transfer("D", "A", 50),
    ]
    assert detect_rings(bank, min_amount=25000, max_len=9) == []


def test_ordered_passes_keeps_forward_time_only():
    members = ["A", "B", "C"]
    forward = [transfer("A", "B", 0), transfer("B", "C", 5), transfer("C", "A", 10),
               transfer("A", "B", 60), transfer("B", "C", 65), transfer("C", "A", 70)]
    passes = ordered_passes(members, forward)
    assert len(passes) == 2
    assert all(len(p) == 3 for p in passes)
    assert all(p[0].ts < p[1].ts < p[2].ts for p in passes)


def test_a_pass_must_finish_inside_the_window():
    members = ["A", "B", "C"]
    slow = [transfer("A", "B", 0), transfer("B", "C", 1000), transfer("C", "A", 2000)]
    assert ordered_passes(members, slow) == []
    assert PASS_WINDOW == timedelta(hours=24)


# ------------------------------------------------------------------- anchoring
def test_anchor_refused_without_supervisor_code(client):
    response = client.post("/api/rings/RX-01/anchor", json={"code": ""})
    assert response.status_code == 403
    assert "supervisor code" in response.json()["detail"]


def test_anchor_refused_with_wrong_code(client, monkeypatch):
    monkeypatch.setattr(app_main, "SUPERVISOR_CODE", "right-code")
    response = client.post("/api/rings/RX-01/anchor", json={"code": "wrong-code"})
    assert response.status_code == 403


def test_anchor_refused_before_a_plan_is_signed_off(client, monkeypatch):
    monkeypatch.setattr(app_main, "SUPERVISOR_CODE", "right-code")
    client.post("/api/rings/RX-01/takedown", json={"legal_basis": "BNSS Sec 106", "actor": "analyst"})
    response = client.post("/api/rings/RX-01/anchor", json={"code": "right-code"})
    assert response.status_code == 409
    assert "signed-off" in response.json()["detail"]


# ---------------------------------------------------------------------- verify
def onchain(sender="0xdf8f4616de4cd19515f5897bb526d948508e68b0", status="success"):
    return {"from": sender, "status": status, "block": 1, "payload": "", "tx_hash": "0x"}


def test_judge_rejects_a_stranger_wallet():
    verdict = app_main._judge(onchain(sender="0x0000000000000000000000000000000000000001"),
                              {"digest": "a" * 64, "ring_id": "RX-01"}, "a" * 64, "RX-01")
    assert verdict["match"] is False
    assert "known Trace X signer" in verdict["reason"]


def test_judge_rejects_pending_and_failed():
    pending = app_main._judge(onchain(status=None), {"digest": "a" * 64, "ring_id": "RX-01"}, "a" * 64, "RX-01")
    assert pending["match"] is None and "not in a block" in pending["reason"]
    failed = app_main._judge(onchain(status="failed"), {"digest": "a" * 64, "ring_id": "RX-01"}, "a" * 64, "RX-01")
    assert failed["match"] is False and "failed on the chain" in failed["reason"]


def test_judge_rejects_a_different_ring():
    verdict = app_main._judge(onchain(), {"digest": "a" * 64, "ring_id": "RX-02"}, "a" * 64, "RX-01")
    assert verdict["match"] is False and "RX-02" in verdict["reason"]


# ---------------------------------------------------------------- dossier, page
def test_dossier_v2_carries_the_transfers_and_the_decision():
    app_main._boot()
    plan = {"status": "approved", "legal_basis": "BNSS Sec 106", "requested_by": "analyst",
            "requested_at": "2026-12-23T22:00:00+05:30", "decided_by": "supervisor",
            "decided_at": "2026-12-23T22:01:00+05:30"}
    dossier = app_main._dossier("RX-01", plan)
    assert dossier["version"] == 2
    assert dossier["decision"]["decided_by"] == "supervisor"
    assert dossier["ring"]["transfers"], "the dossier must carry the transfers behind the score"
    assert "real_data_test" not in dossier, "the Polygon numbers do not belong in a bank dossier"
    assert dossier["ring"]["minutes_per_pass"] >= 0


def test_visitor_text_is_escaped_in_the_page(client):
    page = client.get("/").text
    assert "function esc(" in page
    assert "esc(t.legal_basis)" in page
    assert "esc(t.requested_by)" in page


def test_approve_without_a_code_writes_nothing(client, monkeypatch):
    """The public demo must still sign a plan off, and write nothing."""
    called = []
    monkeypatch.setattr(app_main, "_anchor_now", lambda *a, **k: called.append(a) or {})
    client.post("/api/rings/RX-01/takedown", json={"legal_basis": "BNSS Sec 106", "actor": "analyst"})
    plan = client.post("/api/rings/RX-01/approve", json={"actor": "supervisor", "code": ""}).json()
    assert plan["status"] == "approved"
    assert "anchor" not in plan
    assert called == []


def test_a_plan_anchors_only_once(client, monkeypatch):
    monkeypatch.setattr(app_main, "SUPERVISOR_CODE", "right-code")
    monkeypatch.setattr(app_main, "chain", type("C", (), {"signer_configured": staticmethod(lambda: True)}))
    monkeypatch.setattr(app_main, "_anchor_now", lambda ring, how, plan: {
        "ring_id": ring, "digest": "a" * 64, "payload": "p", "how": how, "at": "now",
        "tx_hash": "0xdead", "status": "anchored", "dossier_text": "{}"})
    client.post("/api/rings/RX-01/takedown", json={"legal_basis": "BNSS Sec 106", "actor": "analyst"})
    client.post("/api/rings/RX-01/approve", json={"actor": "supervisor", "code": "right-code"})
    second = client.post("/api/rings/RX-01/anchor", json={"code": "right-code"})
    assert second.status_code == 409
    assert "already anchored" in second.json()["detail"]


def test_download_returns_the_exact_anchored_bytes(client):
    response = client.get("/api/rings/RX-01/dossier")
    assert response.status_code == 200
    assert response.content == open("data/RX-01-dossier.json", "rb").read()
    assert "attachment" in response.headers["content-disposition"]


def test_verify_refuses_an_unknown_transaction(client):
    response = client.get("/api/rings/RX-01/anchor/verify", params={"tx": "0x" + "1" * 64})
    assert response.status_code == 404


def test_judge_rejects_a_changed_file():
    verdict = app_main._judge(onchain(), {"digest": "b" * 64, "ring_id": "RX-01"}, "a" * 64, "RX-01")
    assert verdict["match"] is False
    assert "does not hash" in verdict["reason"]


def test_summary_shows_the_largest_hop_beside_the_sum(client):
    first = client.get("/api/rings").json()["rings"][0]
    assert (first["largest_hop"], first["moved_per_pass"]) == (92000, 420000)


def test_the_polygon_script_counts_only_forward_running_trips():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "docs" / "polygon" / "find_loops.py"
    spec = importlib.util.spec_from_file_location("polygon_find_loops", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    cycle = ["0xa", "0xb", "0xc"]
    forward = []
    for trip in range(3):
        for i, account in enumerate(cycle):
            forward.append([account, cycle[(i + 1) % 3], "100000000", 1000 + 10 * trip, i])
    assert module.trips_in_time_order(cycle, forward) == 3

    # The same three hops, but each one before the one it is supposed to follow.
    backwards = [[a, cycle[(i + 1) % 3], "100000000", 1000 - i, i] for i, a in enumerate(cycle)]
    assert module.trips_in_time_order(cycle, backwards) == 0


def test_a_weekly_settlement_circle_is_not_frozen():
    from datetime import timedelta

    bank = Bank()
    members = [bank._add_account("business", age=900).id for _ in range(4)]
    for month in range(3):
        for hop in range(4):
            amount = 487_350 * (1 - 0.02 * hop) - month * 1_000
            at = bank._at(4 + 7 * month, 10, 0) + timedelta(minutes=5 * hop)
            bank.transfers.append(Transfer(members[hop], members[(hop + 1) % 4], amount, at))
    bank.transfers.sort(key=lambda t: t.ts)

    rings = {frozenset(r.members): r for r in detect_rings(bank)}
    circle = rings[frozenset(members)]
    assert circle.score >= 70
    assert circle.tier == "escalate"
    assert "nothing corroborates" in circle.tier_label

    # The planted rings still freeze: they carry shape and a corroborating check.
    planted = [frozenset(p) for p in bank.planted]
    assert sum(1 for p in planted if rings[p].tier == "freeze") == 2


def test_only_a_ring_in_the_freeze_tier_asks_for_a_freeze(client):
    for row in client.get("/api/rings").json()["rings"]:
        members = client.get(f"/api/rings/{row['ring_id']}").json()["members"]
        asks = sum(m["needs_approval"] for m in members)
        assert (asks > 0) == (row["tier"] == "freeze"), row["ring_id"]


def test_a_harmless_circle_that_pays_a_supplier_is_not_asked_to_freeze():
    from datetime import timedelta

    from app.engine import member_roles

    bank = Bank()
    members = [bank._add_account("business", age=900).id for _ in range(4)]
    supplier = bank._add_account("business", age=900).id
    for week in range(3):
        day = 4 + 7 * week
        for hop in range(4):
            amount = 487_350 * (1 - 0.02 * hop) - week * 1_000
            at = bank._at(day, 10, 0) + timedelta(minutes=5 * hop)
            bank.transfers.append(Transfer(members[hop], members[(hop + 1) % 4], amount, at))
        bank.transfers.append(Transfer(members[3], supplier, 450_000.5, bank._at(day, 15, 0)))
    bank.transfers.sort(key=lambda t: t.ts)

    ring = next(r for r in detect_rings(bank) if set(r.members) == set(members))
    roles = member_roles(bank, ring)
    assert ring.tier == "escalate"
    assert any(m["role"] == "cash-out" for m in roles)
    assert not any(m["needs_approval"] for m in roles)
