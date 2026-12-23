"""Tests for the chain view, bot rules, deposit check and venue outcomes."""
import json
import os
import sys
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import attest, chainview, main, usdc  # noqa: E402
from app.engine import Bank, Transfer, detect_rings  # noqa: E402
from app.loops import Index, Move, all_loops, loops_through  # noqa: E402


def w(n):
    return "0x" + format(n, "040x")


def ring(first, size, trips, gap, same_tx=False, backwards=False):
    rows = []
    for t in range(trips):
        for i in range(size):
            step = size - 1 - i if backwards else i
            rows.append([w(first + i), w(first + (i + 1) % size), 1000 - 10 * i,
                         100 + t * gap + (0 if same_tx else step), step,
                         f"0x{first}-{t}" + ("" if same_tx else f"-{i}")])
    return rows


def test_deposit_search_agrees_with_full_search():
    index = Index(usdc.moves_from(ring(10, 5, 3, 9000) + ring(30, 3, 4, 9000)))
    assert len(all_loops(index, usdc.WINDOW)["loops"]) == 2
    for wallet in (10, 12, 14):
        found = loops_through(index, w(wallet), usdc.WINDOW)
        assert found["complete"] and [len(x["passes"]) for x in found["loops"]] == [3]
    assert loops_through(index, w(99), usdc.WINDOW)["loops"] == []


def test_backwards_and_one_off_loops_are_ignored():
    rows = ring(10, 4, 3, 90000, backwards=True) + ring(30, 4, 1, 1)
    assert all_loops(Index(usdc.moves_from(rows)), 1000)["loops"] == []


def test_out_of_time_is_never_reported_as_clear():
    index = Index(usdc.moves_from(ring(10, 5, 3, 9000)))
    found = loops_through(index, w(10), usdc.WINDOW, seconds=-1)
    assert found["complete"] is False and found["searched_to"] < 9


def test_a_bot_cadence_loop_is_frozen_like_any_other_ring():
    bank = Bank()
    m = [bank._add_account("business", age=900).id for _ in range(5)]
    for k in range(22):
        for i, amount in enumerate([230000.5, 229000.5, 228500.5, 228000.5, 227000.5]):
            at = bank._at(10, 10, 0) + timedelta(minutes=k * 1.4, seconds=i)
            bank.transfers.append(Transfer(m[i], m[(i + 1) % 5], amount, at))
    rings = {frozenset(r.members): r for r in detect_rings(bank)}
    bot = rings.pop(frozenset(m))
    assert (bot.score, bot.tier) == (78, "freeze")
    assert [r.tier for r in rings.values()] == ["freeze", "freeze", "escalate"]
    # The bot rule was tried and withdrawn: nothing overrides the threshold now.
    import app.engine as engine
    assert not hasattr(engine, "runs_like_a_bot")


@pytest.fixture
def client(tmp_path, monkeypatch):
    rows = (ring(10, 5, 3, 9000) + ring(30, 3, 4, 9000, same_tx=True) + ring(50, 4, 20, 10)
            + ring(70, 3, 3, 9000))
    kinds = {w(n): "eoa" for n in range(10, 80)}
    kinds[w(70)] = "contract"
    path = tmp_path / "slice.json"
    path.write_text(json.dumps({"chain": "Polygon", "token": "USDC", "from_block": 1, "to_block": 2,
                                "transfers_read": 99, "floor_usdc": 285, "kinds": kinds, "rows": rows}))
    monkeypatch.setattr(chainview, "SLICE", str(path))
    chainview._cache.clear()
    with TestClient(main.app) as c:
        yield c
    chainview._cache.clear()


def test_chain_view_gives_each_loop_a_reason(client):
    data = client.get("/api/chain").json()
    verdicts = {x["accounts"][0]["address"][-2:]: x["verdict"] for x in data["loops"]}
    assert sorted(verdicts.values()) == ["Automatic swap", "Needs identification", "Review first", "Runs like a bot"]
    assert data["loops"][0]["verdict"] == "Review first"
    assert all(x["points_available"] == 68 for x in data["loops"])
    assert "freeze" not in json.dumps(data).lower()


def test_deposit_endpoint(client):
    assert len(client.get("/api/deposit", params={"wallet": w(12)}).json()["loops"]) == 1
    assert client.get("/api/deposit", params={"wallet": "0x12"}).status_code == 400


def test_outcome_can_be_read_back():
    data = attest.outcome_data("RX-02", b"dossier", "held")
    assert data.startswith("0xf17325e7")  # attest() on the live contract


def test_a_treasury_label_does_not_excuse_a_loop():
    from app.triage import triage
    route = [w(1), w(2), w(3)]
    trip = [Move(route[i], route[(i + 1) % 3], 300, i, i, f"0x{i}") for i in range(3)]
    kinds = {a: "eoa" for a in route}
    treasury = {w(1): {"name": "Some Treasury", "kind": "treasury"}}
    router = {w(1): {"name": "Some Router", "kind": "router"}}
    assert triage(route, [trip] * 3, kinds, treasury, False, 1)["verdict"] == "Needs identification"
    assert triage(route, [trip] * 3, kinds, router, False, 1)["verdict"] == "Known infrastructure"
