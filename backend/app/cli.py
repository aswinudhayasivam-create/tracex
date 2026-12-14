from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy import select

from backend.app.config import DATABASE_URL, MODEL_META_PATH, MODEL_PATH
from backend.app.core.risk import train_model
from backend.app.core.seed import DEFAULT_PASSWORD, DEMO_USERS, ensure_seed, seed_database
from backend.app.database import engine, init_db, session_scope
from backend.app.models import Account, User


def _prepare_dirs() -> None:
    Path("data").mkdir(parents=True, exist_ok=True)
    if DATABASE_URL.startswith("sqlite:///"):
        db_file = Path(DATABASE_URL.replace("sqlite:///", "", 1))
        if db_file.parent and str(db_file.parent) != ".":
            db_file.parent.mkdir(parents=True, exist_ok=True)
    Path(MODEL_PATH).parent.mkdir(parents=True, exist_ok=True)
    Path(MODEL_META_PATH).parent.mkdir(parents=True, exist_ok=True)


def cmd_seed(reset: bool) -> None:
    _prepare_dirs()
    init_db()
    counts = seed_database(reset=reset) if reset else ensure_seed()
    print(
        f"Seeded database (reset={reset}): "
        f"accounts={counts['accounts']}, transactions={counts['transactions']}, "
        f"users={counts['users']}, cases={counts['cases']}"
    )


def cmd_train() -> None:
    _prepare_dirs()
    init_db()
    ensure_seed()
    meta = train_model()
    metrics = meta.get("metrics", {})
    print(
        "Trained model: "
        f"roc_auc={metrics.get('roc_auc')}, pr_auc={metrics.get('pr_auc')}, "
        f"precision_at_10={metrics.get('precision_at_10')}, "
        f"rule_precision_at_10={metrics.get('rule_precision_at_10')}"
    )


def cmd_reset() -> None:
    _prepare_dirs()
    Account.metadata.drop_all(bind=engine)
    init_db()
    counts = seed_database(reset=False)
    print(
        f"Reset database: "
        f"accounts={counts['accounts']}, transactions={counts['transactions']}, "
        f"users={counts['users']}, cases={counts['cases']}"
    )


def cmd_users() -> None:
    print(f"Demo users (password: {DEFAULT_PASSWORD}):")
    try:
        init_db()
        with session_scope() as db:
            db_users = list(db.scalars(select(User).order_by(User.id.asc())).all())
            if db_users:
                for u in db_users:
                    print(f"  - {u.email} | {u.name} | role={u.role}")
                return
    except Exception:
        pass

    for u in DEMO_USERS:
        print(f"  - {u['email']} | {u['name']} | role={u['role']}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m backend.app.cli", description="TraceGuard backend CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_seed = sub.add_parser("seed", help="Seed synthetic accounts, transactions, users, and cases")
    p_seed.add_argument("--reset", action="store_true", help="Wipe existing rows before seeding")

    sub.add_parser("train", help="Train and persist the XGBoost mule risk model")
    sub.add_parser("reset", help="Drop all tables, recreate schema, and seed fresh data")
    sub.add_parser("users", help="List demo user accounts")

    args = parser.parse_args(argv)
    if args.command == "seed":
        cmd_seed(reset=args.reset)
    elif args.command == "train":
        cmd_train()
    elif args.command == "reset":
        cmd_reset()
    elif args.command == "users":
        cmd_users()


if __name__ == "__main__":
    main()
