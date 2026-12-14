from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from backend.app.core.features import FEATURE_NAMES
from backend.app.core.risk import RULE_TABLE, load_model, rule_reasons

REASON_TEXT: dict[str, dict[str, str]] = {
    "inflow_from_flagged_share": {
        "up": "Money arrived from an account the bank had already flagged: {value_pct}% of the inflow.",
        "down": "None of the money that arrived came from an account already flagged by the bank.",
    },
    "inflow_from_new_account_share": {
        "up": "Freshly opened accounts sent {value_pct}% of the money that arrived here.",
        "down": "The accounts that paid in are long-standing rather than newly opened.",
    },
    "min_sender_age_days": {
        "up": "The youngest account that paid in had existed for only {value} days.",
        "down": "Every account that paid in had been open for a long time.",
    },
    "in_count": {
        "up": "Received {value} incoming credits in the window, well above normal retail traffic.",
        "down": "Only {value} incoming credits arrived in the window, keeping inbound activity low.",
    },
    "out_count": {
        "up": "Sent {value} outgoing transfers in the window, showing rapid outbound movement.",
        "down": "Only {value} outgoing transfers left the account during the window.",
    },
    "in_amount": {
        "up": "Total inflows reached {value} INR in the window, concentrating large funds quickly.",
        "down": "Total inflows were modest at {value} INR across the window.",
    },
    "out_amount": {
        "up": "Total outflows reached {value} INR in the window, draining incoming balances.",
        "down": "Total outflows stayed low at {value} INR across the window.",
    },
    "unique_senders": {
        "up": "Paid by {value} different senders, matching a collection-hub pattern.",
        "down": "Funds came from only {value} sender(s), consistent with routine personal use.",
    },
    "unique_receivers": {
        "up": "Money was dispersed across {value} different receiving accounts.",
        "down": "Outgoing payments went to just {value} receiver(s).",
    },
    "pass_through_ratio": {
        "up": "Almost all the money that arrived left again: {value_pct}% of it was forwarded.",
        "down": "Most incoming money stayed in the account, with only {value_pct}% forwarded.",
    },
    "median_hold_minutes": {
        "up": "Funds sat for a median of just {value} minutes before being forwarded.",
        "down": "Funds were held for a median of {value} minutes before any outbound transfer.",
    },
    "burst_score": {
        "up": "Completed {value} transfers inside a single ten-minute burst.",
        "down": "Transfers were spaced out, peaking at {value} in ten minutes.",
    },
    "fan_out_ratio": {
        "up": "Split incoming funds across multiple receivers at a fan-out ratio of {value}.",
        "down": "Low fan-out ratio of {value} shows funds were not split across many accounts.",
    },
    "round_amount_share": {
        "up": "Transfers used exact round numbers {value_pct}% of the time.",
        "down": "Only {value_pct}% of transfers were round numbers, matching ordinary bills.",
    },
    "structuring_share": {
        "up": "Placed {value_pct}% of transfers just under the 50,000 INR reporting threshold.",
        "down": "No meaningful clustering just below the 50,000 INR threshold ({value_pct}%).",
    },
    "night_share": {
        "up": "Ran {value_pct}% of transactions between midnight and 5 AM.",
        "down": "Almost all transactions occurred during normal daytime hours ({value_pct}% at night).",
    },
    "account_age_days": {
        "up": "Account is only {value} days old, typical of newly opened mule accounts.",
        "down": "Established account open for {value} days reduces mule likelihood.",
    },
    "dormancy_days": {
        "up": "Sat dormant for {value} days before suddenly turning active in this window.",
        "down": "Account had recent prior activity with only {value} days of dormancy.",
    },
    "retention_ratio": {
        "up": "Retained only {value_pct}% of incoming funds instead of holding normal balances.",
        "down": "Retained {value_pct}% of incoming funds in the account.",
    },
    "terminal_share": {
        "up": "Sent {value_pct}% of outflows to terminal accounts with no onward transfers.",
        "down": "Only {value_pct}% of outflows went to terminal accounts.",
    },
    "avg_amount": {
        "up": "Average transfer size was {value} INR, elevated for this account profile.",
        "down": "Average transfer size was routine at {value} INR.",
    },
    "max_amount": {
        "up": "Largest single transfer reached {value} INR during the window.",
        "down": "Largest single transfer stayed modest at {value} INR.",
    },
}

_SHARE_FEATURES = {
    "pass_through_ratio",
    "round_amount_share",
    "structuring_share",
    "night_share",
    "retention_ratio",
    "terminal_share",
}

_INT_FEATURES = {
    "in_count",
    "out_count",
    "unique_senders",
    "unique_receivers",
    "burst_score",
}


def _format_value(feature: str, raw_val: float) -> tuple[str, str]:
    if feature in _INT_FEATURES:
        val_str = str(int(round(raw_val)))
    elif feature in {"in_amount", "out_amount", "avg_amount", "max_amount"}:
        val_str = f"{raw_val:,.0f}"
    elif feature in {"account_age_days", "dormancy_days"}:
        val_str = f"{raw_val:.0f}"
    elif feature == "median_hold_minutes":
        val_str = f"{raw_val:.0f}" if abs(raw_val - round(raw_val)) < 0.05 else f"{raw_val:.1f}"
    else:
        val_str = f"{raw_val:.2f}"

    pct_val = raw_val * 100.0 if feature in _SHARE_FEATURES else raw_val
    pct_str = f"{pct_val:.0f}"
    return val_str, pct_str


def _render_reason_text(feature: str, direction: str, raw_val: float) -> str:
    val_str, pct_str = _format_value(feature, raw_val)
    templates = REASON_TEXT.get(feature)
    if templates and direction in templates:
        text = templates[direction].format(value=val_str, value_pct=pct_str)
    else:
        readable = feature.replace("_", " ").capitalize()
        verb = "increased" if direction == "up" else "reduced"
        text = f"{readable} of {val_str} {verb} the risk score."
    return text[:119]


def explain_with_rules(features: dict[str, Any], top_k: int = 3) -> list[dict[str, Any]]:
    reasons = rule_reasons(features, top_k=top_k)
    results: list[dict[str, Any]] = []
    for item in reasons:
        feat = item["feature"]
        raw_val = float(features.get(feat, 0.0))
        impact = round(float(item["weight"]) / 100.0, 4)
        results.append(
            {
                "feature": feat,
                "value": round(raw_val, 4),
                "impact": impact,
                "direction": "up",
                "text": _render_reason_text(feat, "up", raw_val),
            }
        )
    return results


def _tree_shap_values(model: Any, X_one: pd.DataFrame, feat_names: list[str]):
    """Exact TreeSHAP contributions straight from the booster.

    xgboost 3.x writes base_score in a form the shap package cannot parse, so the
    booster's own pred_contribs is used first: same numbers, no parser in between.
    """
    try:
        import xgboost as xgb

        booster = model.get_booster()
        dmatrix = xgb.DMatrix(X_one, feature_names=feat_names)
        contribs = booster.predict(dmatrix, pred_contribs=True)
        arr = np.asarray(contribs, dtype=float).reshape(-1)
        if arr.size >= len(feat_names):
            return arr[: len(feat_names)]
    except Exception:
        return None
    return None


def explain_account(
    features: dict[str, Any],
    top_k: int = 3,
    raise_on_error: bool = False,
) -> list[dict[str, Any]]:
    try:
        model, meta = load_model()
        feat_names: list[str] = meta.get("feature_names") or FEATURE_NAMES
        row_dict = {k: float(features.get(k, 0.0)) for k in feat_names}
        X_one = pd.DataFrame([row_dict], columns=feat_names)

        arr = _tree_shap_values(model, X_one, feat_names)
        if arr is None:
            import shap

            explainer = shap.TreeExplainer(model)
            shap_vals = explainer.shap_values(X_one)

            # Shape varies by shap and xgboost version: (rows, features) for a binary
            # model, (rows, features, classes) for multiclass, or a list of arrays.
            picked = shap_vals[1] if isinstance(shap_vals, list) and len(shap_vals) > 1 else (
                shap_vals[0] if isinstance(shap_vals, list) else shap_vals)
            arr = np.asarray(picked, dtype=float)
            while arr.ndim > 1:
                arr = arr[0] if arr.shape[0] == 1 else arr[:, -1]
            arr = arr.reshape(-1)

        ranked = sorted(
            zip(feat_names, [float(v) for v in arr]),
            key=lambda pair: (-abs(pair[1]), pair[0]),
        )[:top_k]

        output: list[dict[str, Any]] = []
        for feat, sv in ranked:
            raw_val = row_dict[feat]
            direction = "up" if sv >= 0 else "down"
            output.append(
                {
                    "feature": feat,
                    "value": round(raw_val, 4),
                    "impact": round(sv, 4),
                    "direction": direction,
                    "text": _render_reason_text(feat, direction, raw_val),
                }
            )
        return output
    except Exception:
        if raise_on_error:
            raise
        return explain_with_rules(features, top_k=top_k)


def explain_for_engine(
    features: dict[str, Any],
    engine: str = "model",
    top_k: int = 3,
) -> tuple[list[dict[str, Any]], str]:
    """Reasons that belong to the engine that produced the score.

    A SHAP value is a statement about the model. Showing it beside a rule-derived
    score is a false explanation, so the rules get their own reasons.
    """
    if str(engine).lower() == "rules":
        return explain_with_rules(features, top_k=top_k), "rules"

    try:
        return explain_account(features, top_k=top_k, raise_on_error=True), "model"
    except Exception:
        # The model could not explain the score, so the reasons have to be the rules'.
        return explain_with_rules(features, top_k=top_k), "rules"

