from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.core.seed import DEFAULT_PASSWORD
from tests.conftest import case_id


def _create_ring2_case(client: TestClient, headers: dict[str, str]) -> dict:
    resp = client.post(
        "/api/cases",
        headers=headers,
        json={
            "victim_account_id": "ACC-1002",
            "victim_name": "Mohan Raj",
            "first_receiver_id": "ACC-2101",
            "reported_amount": 60000.0,
            "incident_at": "2026-11-27T15:40:00",
            "narrative": "Refundable deposit scam test case.",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "synthetic" in body["notice"].lower()


def test_login_success_and_failure(client: TestClient) -> None:
    ok = client.post(
        "/api/auth/login",
        json={"email": "analyst@traceguard.demo", "password": DEFAULT_PASSWORD},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["access_token"]
    assert data["user"]["role"] == "analyst"

    bad = client.post(
        "/api/auth/login",
        json={"email": "analyst@traceguard.demo", "password": "WrongPassword#999"},
    )
    assert bad.status_code == 401


def test_protected_endpoints_require_token(client: TestClient) -> None:
    protected = [
        ("GET", "/api/auth/me", None),
        ("GET", "/api/cases", None),
        (
            "POST",
            "/api/cases",
            {
                "victim_account_id": "ACC-1002",
                "victim_name": "Mohan Raj",
                "first_receiver_id": "ACC-2101",
                "reported_amount": 60000.0,
                "incident_at": "2026-11-27T15:40:00",
                "narrative": "Unauthorized attempt",
            },
        ),
        ("GET", "/api/cases/1", None),
        (
            "POST",
            "/api/cases/1/decisions",
            {"account_id": "ACC-2001", "chosen_action": "monitor"},
        ),
        ("GET", "/api/approvals", None),
        ("POST", "/api/approvals/1/approve", {"note": "ok"}),
        ("POST", "/api/approvals/1/reject", {"note": "no"}),
        ("GET", "/api/audit", None),
        (
            "POST",
            "/api/prepayment/check",
            {"payee_account_id": "ACC-2001", "amount": 5000.0},
        ),
        ("GET", "/api/model-card", None),
        ("GET", "/api/engines", None),
    ]
    for method, path, payload in protected:
        resp = client.request(method, path, json=payload)
        assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"


def test_viewer_permissions(
    client: TestClient,
    viewer_headers: dict[str, str],
) -> None:
    cid = case_id(client, viewer_headers)
    read_resp = client.get(f"/api/cases/{cid}", headers=viewer_headers)
    assert read_resp.status_code == 200

    create_resp = client.post(
        "/api/cases",
        headers=viewer_headers,
        json={
            "victim_account_id": "ACC-1002",
            "victim_name": "Mohan Raj",
            "first_receiver_id": "ACC-2101",
            "reported_amount": 60000.0,
            "incident_at": "2026-11-27T15:40:00",
            "narrative": "Viewer should not create",
        },
    )
    assert create_resp.status_code == 403

    decide_resp = client.post(
        f"/api/cases/{cid}/decisions",
        headers=viewer_headers,
        json={"account_id": "ACC-2001", "chosen_action": "monitor"},
    )
    assert decide_resp.status_code == 403


def test_analyst_create_case_and_monitor_vs_hold_validation(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    created = _create_ring2_case(client, analyst_headers)
    assert created["reference"].startswith("MR-")
    new_case_id = created["id"]

    mon = client.post(
        f"/api/cases/{new_case_id}/decisions",
        headers=analyst_headers,
        json={
            "account_id": "ACC-2103",
            "chosen_action": "monitor",
            "note": "Low hop velocity, keep watching.",
        },
    )
    assert mon.status_code == 200, mon.text
    assert mon.json()["status"] == "accepted"

    bad_hold = client.post(
        f"/api/cases/{new_case_id}/decisions",
        headers=analyst_headers,
        json={
            "account_id": "ACC-2101",
            "chosen_action": "hold",
            "legal_basis": "   ",
        },
    )
    assert bad_hold.status_code == 400


def test_hold_approval_and_rejection_workflow_and_audit(
    client: TestClient,
    analyst_headers: dict[str, str],
    supervisor_headers: dict[str, str],
) -> None:
    created = _create_ring2_case(client, analyst_headers)
    cid = created["id"]

    hold1 = client.post(
        f"/api/cases/{cid}/decisions",
        headers=analyst_headers,
        json={
            "account_id": "ACC-2101",
            "chosen_action": "hold",
            "legal_basis": "CrPC Sec 102 / NCRP ref 2026-991",
            "note": "Primary mule entry account",
        },
    )
    assert hold1.status_code == 200, hold1.text
    d1 = hold1.json()
    assert d1["status"] == "pending_approval"

    hold2 = client.post(
        f"/api/cases/{cid}/decisions",
        headers=analyst_headers,
        json={
            "account_id": "ACC-2102",
            "chosen_action": "hold",
            "legal_basis": "CrPC Sec 102 / NCRP ref 2026-992",
            "note": "Cashout current account",
        },
    )
    assert hold2.status_code == 200, hold2.text
    d2 = hold2.json()
    assert d2["status"] == "pending_approval"

    analyst_approvals = client.get("/api/approvals", headers=analyst_headers)
    assert analyst_approvals.status_code == 403

    sup_approvals = client.get("/api/approvals", headers=supervisor_headers)
    assert sup_approvals.status_code == 200
    pending_ids = {row["id"] for row in sup_approvals.json()}
    assert d1["id"] in pending_ids
    assert d2["id"] in pending_ids

    approved = client.post(
        f"/api/approvals/{d1['id']}/approve",
        headers=supervisor_headers,
        json={"note": "Legal basis verified", "legal_basis": d1["legal_basis"]},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    rejected = client.post(
        f"/api/approvals/{d2['id']}/reject",
        headers=supervisor_headers,
        json={"note": "Insufficient beneficiary KYC match", "legal_basis": d2["legal_basis"]},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"

    # Analysts read the audit trail of the cases they work; only approval is restricted.
    analyst_audit = client.get("/api/audit", headers=analyst_headers)
    assert analyst_audit.status_code == 200
    assert "decision.pending_approval" in [e["action"] for e in analyst_audit.json()]

    sup_audit = client.get("/api/audit", headers=supervisor_headers)
    assert sup_audit.status_code == 200
    actions = [entry["action"] for entry in sup_audit.json()]
    assert "decision.pending_approval" in actions
    assert "decision.approved" in actions
    assert "decision.rejected" in actions


def test_case_detail_nodes_and_edges_shape(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    cid = case_id(client, analyst_headers)
    resp = client.get(f"/api/cases/{cid}", headers=analyst_headers)
    assert resp.status_code == 200, resp.text
    detail = resp.json()

    assert len(detail["nodes"]) >= 2
    assert len(detail["edges"]) >= 1
    for node in detail["nodes"]:
        assert "risk_score" in node and isinstance(node["risk_score"], (int, float))
        assert node["tier"] in {"monitor", "verify", "escalate", "hold"}
        assert node["recommended_action"] in {"monitor", "verify", "escalate", "hold"}
        assert len(node["reasons"]) >= 1


def test_prepayment_check_known_and_unknown(
    client: TestClient,
    analyst_headers: dict[str, str],
) -> None:
    red_resp = client.post(
        "/api/prepayment/check",
        headers=analyst_headers,
        json={"payee_account_id": "ACC-2001", "amount": 50000.0},
    )
    assert red_resp.status_code == 200, red_resp.text
    red_body = red_resp.json()
    assert red_body["known"] is True
    assert red_body["nudge"] == "red"

    unknown_resp = client.post(
        "/api/prepayment/check",
        headers=analyst_headers,
        json={"payee_account_id": "ACC-9999", "amount": 5000.0},
    )
    assert unknown_resp.status_code == 200, unknown_resp.text
    unknown_body = unknown_resp.json()
    assert unknown_body["known"] is False
    assert unknown_body["nudge"] == "unknown"


def test_reasons_match_the_engine_that_produced_the_score(client, analyst_headers, monkeypatch):
    """A rule-sourced score must never be explained with SHAP values, and vice versa."""
    from backend.app.core import risk
    from backend.app.core.risk import RULE_TABLE

    rule_keys = {row["key"] for row in RULE_TABLE}

    baseline = client.get("/api/cases/1", headers=analyst_headers)
    assert baseline.status_code == 200
    model_nodes = [n for n in baseline.json()["nodes"] if n["reason_source"] == "model"]
    assert model_nodes, "with the model loaded, at least one node must be explained by the model"

    def _no_model():
        raise RuntimeError("model unavailable for this test")

    monkeypatch.setattr(risk, "load_model", _no_model)
    fallback = client.get("/api/cases/1", headers=analyst_headers)
    assert fallback.status_code == 200
    for node in fallback.json()["nodes"]:
        assert node["reason_source"] == "rules", node["account_id"]
        assert node["reasons"], node["account_id"]
        for reason in node["reasons"]:
            assert reason["feature"] in rule_keys, (node["account_id"], reason["feature"])
