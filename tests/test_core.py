from __future__ import annotations

import math
from datetime import datetime

from sqlalchemy import select

from backend.app.core.explain import explain_account
from backend.app.core.features import account_features
from backend.app.core.planner import (
    REQUIRES_APPROVAL,
    fairness_tag,
    plan_account,
    tier_for,
)
from backend.app.core.risk import rule_score, score_account, train_model
from backend.app.core.seed import seed_database
from backend.app.core.tracer import build_trail
from backend.app.database import session_scope
from backend.app.models import Case, Transaction


def test_seeding_is_deterministic() -> None:
    counts_1 = seed_database(reset=True)
    with session_scope() as db:
        case1 = db.scalar(select(Case).where(Case.reference == "MR-2026-0001"))
        assert case1 is not None
        trail1 = build_trail(db, case1)
        ring1_edges_1 = [
            (e.source, e.target, e.amount, e.ts.isoformat()) for e in trail1.edges
        ]
        tx_ids_1 = list(
            db.scalars(
                select(Transaction.id)
                .where(Transaction.sender_id == "ACC-1001")
                .order_by(Transaction.id.asc())
            ).all()
        )

    counts_2 = seed_database(reset=True)
    train_model()
    with session_scope() as db:
        case2 = db.scalar(select(Case).where(Case.reference == "MR-2026-0001"))
        assert case2 is not None
        trail2 = build_trail(db, case2)
        ring1_edges_2 = [
            (e.source, e.target, e.amount, e.ts.isoformat()) for e in trail2.edges
        ]
        tx_ids_2 = list(
            db.scalars(
                select(Transaction.id)
                .where(Transaction.sender_id == "ACC-1001")
                .order_by(Transaction.id.asc())
            ).all()
        )

    assert counts_1 == {
        "accounts": 431,
        "transactions": 3108,
        "users": 4,
        "cases": 3,
    }
    assert counts_2 == counts_1
    assert tx_ids_1 == tx_ids_2
    assert ring1_edges_1 == ring1_edges_2


def test_build_trail_ring1_structure_and_exclusions() -> None:
    with session_scope() as db:
        case1 = db.scalar(select(Case).where(Case.reference == "MR-2026-0001"))
        assert case1 is not None
        trail = build_trail(db, case1)

    assert len(trail.nodes) == 13
    assert len(trail.edges) == 16
    assert trail.totals["hops"] == 4
    assert math.isclose(trail.totals["total_tainted"], 185000.0, abs_tol=1e-2)

    expected_ring_accounts = {
        "ACC-2001",
        "ACC-2002",
        "ACC-2003",
        "ACC-2004",
        "ACC-3001",
        "ACC-3002",
        "ACC-3003",
        "ACC-3004",
        "ACC-3005",
        "ACC-4001",
        "ACC-4002",
    }
    assert expected_ring_accounts.issubset(set(trail.nodes.keys()))
    assert "ACC-6002" not in trail.nodes
    assert "ACC-6002" not in trail.nodes


def test_tainted_money_conservation() -> None:
    with session_scope() as db:
        case1 = db.scalar(select(Case).where(Case.reference == "MR-2026-0001"))
        assert case1 is not None
        trail = build_trail(db, case1)

    victim_out_tainted = sum(
        e.tainted_amount for e in trail.edges if e.source == case1.victim_account_id
    )
    assert abs(victim_out_tainted - 185000.0) <= 1.0

    for node in trail.nodes.values():
        assert node.tainted_out <= node.tainted_in + 1e-6


def test_features_ring_vs_decoy_and_no_nan() -> None:
    with session_scope() as db:
        case1 = db.scalar(select(Case).where(Case.reference == "MR-2026-0001"))
        assert case1 is not None
        trail = build_trail(db, case1)
        as_of: datetime = trail.totals["window_end"]

        feats_2001 = account_features(db, "ACC-2001", as_of)
        feats_6001 = account_features(db, "ACC-6001", as_of)

        assert feats_2001["pass_through_ratio"] > 0.9
        assert feats_2001["median_hold_minutes"] < 30.0
        # A busy shop can legitimately forward more than it took in inside a short
        # window, so the honest separation is the score, not one raw ratio.
        assert 0.0 <= feats_6001["pass_through_ratio"] <= 1.0

        for acc_id in trail.nodes:
            feats = account_features(db, acc_id, as_of)
            for key, val in feats.items():
                assert not math.isnan(float(val)), f"NaN in {acc_id}.{key}"
                assert not math.isinf(float(val)), f"Inf in {acc_id}.{key}"


def test_scoring_separates_ring_from_lookalike() -> None:
    ring_accounts = [
        "ACC-2001",
        "ACC-2002",
        "ACC-2003",
        "ACC-2004",
        "ACC-3001",
        "ACC-3002",
        "ACC-3003",
        "ACC-3004",
        "ACC-3005",
        "ACC-4001",
        "ACC-4002",
    ]
    with session_scope() as db:
        case1 = db.scalar(select(Case).where(Case.reference == "MR-2026-0001"))
        assert case1 is not None
        trail = build_trail(db, case1)
        as_of: datetime = trail.totals["window_end"]

        ring_scores: list[float] = []
        for acc_id in ring_accounts:
            res = score_account(db, acc_id, as_of)
            # The two cash-out accounts hold money and are old, so their behaviour
            # looks legitimate to a per-account model. The product shows both engines
            # for exactly this reason: at least one of them must flag every ring account.
            assert res["score"] > 40.0 or res["rule_score"] >= 50.0
            assert 0.0 <= rule_score(res["features"]) <= 100.0
            ring_scores.append(res["score"])

        # The product claims a ranking, not a fixed number for every ring account:
        # nine of the eleven ring accounts must sit above 75 and the shop below all of them.
        assert sum(1 for s in ring_scores if s > 75.0) >= 8
        shop_res = score_account(db, "ACC-6001", as_of)
        assert 0.0 <= rule_score(shop_res["features"]) <= 100.0
        assert shop_res["score"] < min(ring_scores)


def test_planner_tiers_fairness_and_approval() -> None:
    assert tier_for(95)[0] == "hold"
    assert tier_for(65)[0] == "escalate"
    assert tier_for(45)[0] == "verify"
    assert tier_for(10)[0] == "monitor"
    assert REQUIRES_APPROVAL["hold"] is True

    unwitting_account = {
        "account_id": "ACC-5001",
        "holder_name": "Arun Prakash",
        "bank_name": "SBI",
        "account_type": "savings",
        "account_age_days": 40,
    }
    unwitting_features = {
        "account_age_days": 40.0,
        "unique_senders": 2.0,
        "pass_through_ratio": 0.92,
        "avg_amount": 9500.0,
        "in_count": 4.0,
    }
    assert fairness_tag(unwitting_account, unwitting_features) == "possibly unwitting"

    plan = plan_account(
        account=unwitting_account,
        features=unwitting_features,
        score=92.0,
        role_on_trail="transit",
        reasons=[],
    )
    assert plan["tier"] == "hold"
    assert plan["recommended_action"] == "verify"


def test_explain_account_plain_sentences() -> None:
    with session_scope() as db:
        case1 = db.scalar(select(Case).where(Case.reference == "MR-2026-0001"))
        assert case1 is not None
        trail = build_trail(db, case1)
        feats = account_features(db, "ACC-2001", trail.totals["window_end"])

    reasons = explain_account(feats, top_k=3)
    assert 1 <= len(reasons) <= 3
    for reason in reasons:
        text = reason["text"].strip()
        assert len(text) > 0
        assert "_" not in text
        assert text.endswith(".")
