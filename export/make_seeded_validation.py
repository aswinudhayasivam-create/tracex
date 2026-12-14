"""Dump seeded features plus the Python engine's score, so the JavaScript evaluator
can be checked against the engine that produced the demo's numbers.

Covers every account in the seeded dataset, not only the case nodes.
"""
import json, pathlib
import pandas as pd
from sqlalchemy import select

from backend.app.database import init_db, session_scope
from backend.app.core import seed, tracer, features, risk
from backend.app.core.features import FEATURE_NAMES
from backend.app import models

init_db()
counts = seed.ensure_seed()
print("seeded:", counts)

model, meta = risk.load_model()
feat_names = meta.get("feature_names") or FEATURE_NAMES

rows = []
with session_scope() as db:
    case = db.scalar(select(models.Case).where(models.Case.reference == "MR-2026-0001"))
    trail = tracer.build_trail(db, case)
    window_end = trail.totals["window_end"]
    account_ids = [a.id for a in db.scalars(select(models.Account).order_by(models.Account.id.asc())).all()]
    for acc_id in account_ids:
        feats = features.account_features(db, acc_id, window_end)
        frame = pd.DataFrame([{k: float(feats.get(k, 0.0)) for k in feat_names}], columns=feat_names)
        prob = float(model.predict_proba(frame)[0, 1])
        rows.append({
            "account_id": acc_id,
            "in_case": acc_id in trail.nodes,
            "features": {k: float(feats.get(k, 0.0)) for k in FEATURE_NAMES},
            "python_probability": prob,
            "python_score": risk.score_with_engine(feats)[0],
        })

pathlib.Path("/tmp/seeded_val.json").write_text(json.dumps(rows))
print("accounts:", len(rows), "| in case:", sum(1 for r in rows if r["in_case"]))
