from __future__ import annotations

from pathlib import Path

import os

import uvicorn

from backend.app.config import DATABASE_URL, MODEL_META_PATH, MODEL_PATH
from backend.app.core.risk import train_model
from backend.app.core.seed import DEFAULT_PASSWORD, DEMO_USERS, ensure_seed
from backend.app.database import init_db


def _ensure_data_dirs() -> None:
    Path("data").mkdir(parents=True, exist_ok=True)
    if DATABASE_URL.startswith("sqlite:///"):
        db_file = Path(DATABASE_URL.replace("sqlite:///", "", 1))
        if db_file.parent and str(db_file.parent) != ".":
            db_file.parent.mkdir(parents=True, exist_ok=True)
    Path(MODEL_PATH).parent.mkdir(parents=True, exist_ok=True)
    Path(MODEL_META_PATH).parent.mkdir(parents=True, exist_ok=True)


def main() -> None:
    _ensure_data_dirs()

    init_db()
    print("[1/3] Database initialized.")

    counts = ensure_seed()
    print(
        f"[2/3] Seed ready: {counts['accounts']} accounts, "
        f"{counts['transactions']} transactions, {counts['cases']} cases."
    )

    if not Path(MODEL_PATH).exists() or not Path(MODEL_META_PATH).exists():
        meta = train_model()
        auc = meta.get("metrics", {}).get("roc_auc", 0.0)
        print(f"[3/3] Risk model trained (ROC-AUC={auc:.4f}).")
    else:
        print("[3/3] Risk model loaded from disk.")

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    print(f"\nTraceGuard Demo running at http://{host}:{port}")
    print(f"Shared password for all demo users: {DEFAULT_PASSWORD}")
    for u in DEMO_USERS:
        print(f"  - {u['role']:10s} | {u['email']} ({u['name']})")
    print()

    uvicorn.run("backend.app.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
