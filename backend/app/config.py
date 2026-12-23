import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = Path(os.environ.get("TRACEGUARD_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.environ.get(
    "TRACEGUARD_DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'traceguard.db').as_posix()}",
)

JWT_SECRET = os.environ.get("TRACEGUARD_JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError(
        "TRACEGUARD_JWT_SECRET is not set. Set it to a long random string "
        "before starting Trace X; there is no default secret."
    )
JWT_ALGORITHM = "HS256"
TOKEN_TTL_MINUTES = 480

MODEL_PATH = DATA_DIR / "risk_model.joblib"
MODEL_META_PATH = DATA_DIR / "risk_model_meta.json"

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

TRACE_DEPTH = 4
TRACE_WINDOW_HOURS = 48

TIERS = [
    (80, "hold", "Hold request"),
    (60, "escalate", "Escalate to fraud cell"),
    (40, "verify", "Verify holder"),
    (0, "monitor", "Monitor"),
]


DEMO_NOTICE = (
    "Synthetic dataset. No real bank, UPI or customer data is used. "
    "Every number in this demo is a demonstration on generated transactions."
)
