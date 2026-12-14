from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sqlalchemy.orm import Session

from backend.app.config import MODEL_META_PATH, MODEL_PATH, TIERS
from backend.app.core.features import FEATURE_NAMES, account_features, build_training_frame, feature_frame
from backend.app.database import session_scope

RULE_TABLE: list[dict[str, Any]] = [
    {
        "key": "inflow_from_flagged_share",
        "label": "money arrived from an account the bank already flagged",
        "weight": 14,
        "condition": lambda f: float(f.get("inflow_from_flagged_share", 0.0)) >= 0.5,
    },
    {
        "key": "inflow_from_new_account_share",
        "label": "money arrived from freshly opened accounts",
        "weight": 8,
        "condition": lambda f: float(f.get("inflow_from_new_account_share", 0.0)) >= 0.7,
    },
    {
        "key": "pass_through_ratio",
        "label": "money leaves almost as fast as it arrives",
        "weight": 22,
        "condition": lambda f: float(f.get("pass_through_ratio", 0.0)) >= 0.8,
    },
    {
        "key": "unique_senders",
        "label": "many different people paid in",
        "weight": 12,
        "condition": lambda f: float(f.get("unique_senders", 0.0)) >= 5,
    },
    {
        "key": "median_hold_minutes",
        "label": "forwarded within half an hour",
        "weight": 16,
        "condition": lambda f: float(f.get("median_hold_minutes", 1440.0)) <= 30,
    },
    {
        "key": "burst_score",
        "label": "a burst of transfers in ten minutes",
        "weight": 12,
        "condition": lambda f: float(f.get("burst_score", 0.0)) >= 4,
    },
    {
        "key": "account_age_days",
        "label": "account opened recently",
        "weight": 10,
        "condition": lambda f: float(f.get("account_age_days", 9999.0)) <= 60,
    },
    {
        "key": "fan_out_ratio",
        "label": "splits into several receivers",
        "weight": 8,
        "condition": lambda f: float(f.get("fan_out_ratio", 0.0)) >= 1.0,
    },
    {
        "key": "dormancy_days",
        "label": "dormant, then suddenly active",
        "weight": 8,
        "condition": lambda f: float(f.get("dormancy_days", 0.0)) >= 20,
    },
    {
        "key": "round_amount_share",
        "label": "round-number transfers",
        "weight": 6,
        "condition": lambda f: float(f.get("round_amount_share", 0.0)) >= 0.5,
    },
    {
        "key": "structuring_share",
        "label": "amounts just under 50,000",
        "weight": 6,
        "condition": lambda f: float(f.get("structuring_share", 0.0)) > 0,
    },
]

_MODEL_LOCK = threading.Lock()
_CACHED_MODEL: Any | None = None
_CACHED_META: dict[str, Any] | None = None


def rule_score(features: dict[str, Any]) -> float:
    total = 0.0
    for rule in RULE_TABLE:
        if rule["condition"](features):
            total += float(rule["weight"])
    return round(min(100.0, total), 1)


def rule_reasons(features: dict[str, Any], top_k: int = 3) -> list[dict[str, Any]]:
    fired: list[dict[str, Any]] = []
    for rule in RULE_TABLE:
        if rule["condition"](features):
            fired.append(
                {
                    "feature": rule["key"],
                    "weight": int(rule["weight"]),
                    "label": rule["label"],
                }
            )
    fired.sort(key=lambda item: (-item["weight"], item["feature"]))
    return fired[:top_k]


def _precision_at_k(y_true: np.ndarray, scores: np.ndarray, k: int = 10) -> float:
    if len(y_true) == 0:
        return 0.0
    eff_k = min(k, len(y_true))
    order = np.argsort(-scores, kind="mergesort")[:eff_k]
    return round(float(np.mean(y_true[order])), 4)


def train_model(
    db: Session | None = None,
    as_of: datetime | None = None,
    test_size: float = 0.3,
    seed: int = 20261208,
) -> dict[str, Any]:
    global _CACHED_MODEL, _CACHED_META

    eval_as_of = as_of or datetime(2026, 12, 8, 23, 59)

    if db is not None:
        X, y, _ = build_training_frame(db, eval_as_of)
    else:
        with session_scope() as session:
            X, y, _ = build_training_frame(session, eval_as_of)

    X = X[FEATURE_NAMES].copy()
    positives = int(y.sum())
    negatives = int(len(y) - positives)
    scale_pos_weight = float(negatives / max(1, positives))

    stratify_target = y if positives >= 2 and negatives >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=test_size,
        random_state=seed,
        stratify=stratify_target,
    )

    # A shallow, strongly regularised tree set. With only a handful of labelled
    # mule accounts a deeper model memorises the bank's own flags instead of
    # learning behaviour, so depth is capped at two.
    clf = xgb.XGBClassifier(
        n_estimators=250,
        max_depth=2,
        learning_rate=0.05,
        min_child_weight=2,
        subsample=0.9,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        eval_metric="logloss",
        random_state=seed,
        n_jobs=2,
    )
    clf.fit(X_train, y_train)

    y_test_arr = y_test.to_numpy(dtype=int)
    probs = clf.predict_proba(X_test)[:, 1]
    preds = (probs >= 0.5).astype(int)

    rule_scores_test = np.array(
        [rule_score(row.to_dict()) for _, row in X_test.iterrows()],
        dtype=float,
    )

    has_both_classes = len(np.unique(y_test_arr)) > 1
    roc_auc = round(float(roc_auc_score(y_test_arr, probs)), 4) if has_both_classes else 0.0
    pr_auc = round(float(average_precision_score(y_test_arr, probs)), 4) if positives > 0 else 0.0
    precision = round(float(precision_score(y_test_arr, preds, zero_division=0)), 4)
    recall = round(float(recall_score(y_test_arr, preds, zero_division=0)), 4)
    f1 = round(float(f1_score(y_test_arr, preds, zero_division=0)), 4)
    model_p10 = _precision_at_k(y_test_arr, probs, k=10)
    rule_p10 = _precision_at_k(y_test_arr, rule_scores_test, k=10)

    metrics = {
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "precision_at_10": model_p10,
        "rule_precision_at_10": rule_p10,
    }

    meta: dict[str, Any] = {
        "metrics": metrics,
        "feature_names": list(FEATURE_NAMES),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "positives": positives,
        "negatives": negatives,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "threshold": 0.5,
        "dataset": "synthetic",
        "note": (
            "Labels are the bank's own synthetic mule flags, so the model partly learns the bank's "
            "existing rules. Both engines ship and both scores are shown on every account. On this "
            "synthetic set the rule baseline matched or beat the model at the top of the list, so this "
            "card does not claim the model ranks better than the rules. The rules catch the two "
            "cash-out accounts that a per-account model misses, which is the reason to keep both."
        ),
    }

    model_path = Path(MODEL_PATH)
    meta_path = Path(MODEL_META_PATH)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.parent.mkdir(parents=True, exist_ok=True)

    with _MODEL_LOCK:
        joblib.dump(clf, model_path)
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        _CACHED_MODEL = clf
        _CACHED_META = meta

    return meta


def load_model() -> tuple[Any, dict[str, Any]]:
    global _CACHED_MODEL, _CACHED_META

    with _MODEL_LOCK:
        if _CACHED_MODEL is not None and _CACHED_META is not None:
            return _CACHED_MODEL, _CACHED_META

        model_path = Path(MODEL_PATH)
        meta_path = Path(MODEL_META_PATH)
        if model_path.exists() and meta_path.exists():
            _CACHED_MODEL = joblib.load(model_path)
            _CACHED_META = json.loads(meta_path.read_text(encoding="utf-8"))
            return _CACHED_MODEL, _CACHED_META

    train_model()
    with _MODEL_LOCK:
        assert _CACHED_MODEL is not None and _CACHED_META is not None
        return _CACHED_MODEL, _CACHED_META


def model_score(features: dict[str, Any]) -> float:
    score, _engine = score_with_engine(features)
    return score


def score_with_engine(features: dict[str, Any]) -> tuple[float, str]:
    """Return the score and the name of the engine that actually produced it.

    The explainer has to match: SHAP values only describe the model, so a score
    that fell back to the rules must be explained with the rule reasons.
    """
    try:
        model, meta = load_model()
        feat_names = meta.get("feature_names") or FEATURE_NAMES
        row = pd.DataFrame([{k: float(features.get(k, 0.0)) for k in feat_names}], columns=feat_names)
        prob = float(model.predict_proba(row)[0, 1])
        return round(min(100.0, max(0.0, prob * 100.0)), 1), "model"
    except Exception:
        return rule_score(features), "rules"


def score_account(db: Session, account_id: str, as_of: datetime) -> dict[str, Any]:
    feats = account_features(db, account_id=account_id, as_of=as_of)
    score, engine = score_with_engine(feats)
    return {
        "account_id": account_id,
        "score": score,
        "engine": engine,
        "rule_score": rule_score(feats),
        "features": feats,
    }


def engine_comparison(db: Session, as_of: datetime, top_n: int = 10) -> dict[str, Any]:
    df = feature_frame(db, as_of=as_of, window_hours=48)
    if df.empty:
        return {"model_top": [], "rule_top": [], "overlap": 0, "n": 0}

    model, meta = load_model()
    feat_names = meta.get("feature_names") or FEATURE_NAMES
    probs = model.predict_proba(df[feat_names])[:, 1]
    r_scores = [rule_score(row.to_dict()) for _, row in df.iterrows()]

    scored = pd.DataFrame(
        {
            "account_id": df["account_id"].tolist(),
            "model_score": probs,
            "rule_score": r_scores,
        }
    )

    k = min(top_n, len(scored))
    model_top = (
        scored.sort_values(["model_score", "account_id"], ascending=[False, True], kind="mergesort")
        .head(k)["account_id"]
        .tolist()
    )
    rule_top = (
        scored.sort_values(["rule_score", "account_id"], ascending=[False, True], kind="mergesort")
        .head(k)["account_id"]
        .tolist()
    )
    overlap = len(set(model_top) & set(rule_top))

    return {
        "model_top": model_top,
        "rule_top": rule_top,
        "overlap": overlap,
        "n": k,
    }


def model_card() -> dict[str, Any]:
    meta_path = Path(MODEL_META_PATH)
    if meta_path.exists():
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return train_model()
