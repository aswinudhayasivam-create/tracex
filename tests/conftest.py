"""Test configuration: a throwaway SQLite database, seeded and trained once."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterator

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The env var has to be set before backend.app.config is imported anywhere.
TEST_DB = Path("/tmp/mule_ring_test.db")
os.environ["TRACEGUARD_DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ.setdefault("TRACEGUARD_JWT_SECRET", "test-secret")


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment() -> Iterator[None]:
    from fastapi.testclient import TestClient  # noqa: F401  (import check)

    from backend.app.core.risk import train_model
    from backend.app.core.seed import seed_database
    from backend.app.database import init_db

    if TEST_DB.exists():
        TEST_DB.unlink()

    init_db()
    seed_database(reset=True)
    train_model()
    yield


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from backend.app.main import app

    with TestClient(app) as test_client:
        yield test_client


def _headers(client, email: str) -> dict[str, str]:
    from backend.app.core.seed import DEFAULT_PASSWORD

    response = client.post("/api/auth/login", json={"email": email, "password": DEFAULT_PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def analyst_headers(client):
    return _headers(client, "analyst@traceguard.demo")


@pytest.fixture()
def supervisor_headers(client):
    return _headers(client, "supervisor@traceguard.demo")


@pytest.fixture()
def viewer_headers(client):
    return _headers(client, "viewer@traceguard.demo")


@pytest.fixture()
def admin_headers(client):
    return _headers(client, "admin@traceguard.demo")


def case_id(client, headers) -> int:
    """First seeded case id, usable as a plain helper inside tests."""
    cases = client.get("/api/cases", headers=headers).json()
    assert cases, "no seeded cases"
    return cases[-1]["id"]
