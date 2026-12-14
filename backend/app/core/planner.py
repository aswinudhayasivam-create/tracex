from __future__ import annotations

from datetime import datetime
from typing import Any

from backend.app.config import TIERS

ACTION_LABELS: dict[str, str] = {
    "monitor": "Monitor",
    "verify": "Verify holder",
    "escalate": "Escalate to fraud cell",
    "hold": "Hold request",
}

ACTION_DETAIL: dict[str, str] = {
    "monitor": "Keep automated transaction alerts active and review again if outbound velocity spikes.",
    "verify": "Contact the account holder to verify recent credits and confirm source of funds before restricting access.",
    "escalate": "Send the trail packet and velocity evidence to the cyber fraud cell for coordinated beneficiary tracing.",
    "hold": "Ask the supervisor to freeze outbound movement on this account, with the legal basis recorded.",
}

REQUIRES_APPROVAL: dict[str, bool] = {
    "hold": True,
    "escalate": False,
    "verify": False,
    "monitor": False,
}


def tier_for(score: float) -> tuple[str, str]:
    s = float(score)
    for entry in TIERS:
        if isinstance(entry, dict):
            low = float(entry.get("min", entry.get("low", 0.0)))
            high = float(entry.get("max", entry.get("high", 100.0)))
            key = str(entry.get("key", entry.get("tier", "monitor")))
            label = str(entry.get("label", ACTION_LABELS.get(key, key.title())))
        else:
            # Supports (low, high, key, label) or (threshold, key, label)
            if len(entry) >= 4:
                low, high, key, label = float(entry[0]), float(entry[1]), str(entry[2]), str(entry[3])
            else:
                low, key, label = float(entry[0]), str(entry[1]), str(entry[2])
                high = 100.0
        if low <= s <= high or (s >= low and high >= 100.0):
            return key, label

    if s >= 80.0:
        return "hold", "Critical"
    if s >= 60.0:
        return "escalate", "High"
    if s >= 35.0:
        return "verify", "Medium"
    return "monitor", "Low"


def _resolve_age_days(account: Any, features: dict[str, Any]) -> float:
    if isinstance(account, dict):
        if "account_age_days" in account and account["account_age_days"] is not None:
            return float(account["account_age_days"])
        return float(features.get("account_age_days", 9999.0))

    if hasattr(account, "age_days") and callable(account.age_days):
        try:
            return float(account.age_days(datetime.now()))
        except TypeError:
            try:
                return float(account.age_days())
            except Exception:
                pass

    if "account_age_days" in features:
        return float(features["account_age_days"])
    return 9999.0


def fairness_tag(account: Any, features: dict[str, Any]) -> str | None:
    age_days = _resolve_age_days(account, features)
    if (
        age_days < 120
        and float(features.get("unique_senders", 99)) <= 3
        and float(features.get("pass_through_ratio", 0.0)) >= 0.8
        and float(features.get("avg_amount", 999999.0)) <= 20000
        and float(features.get("in_count", 0)) >= 2
    ):
        return "possibly unwitting"
    return None


def fairness_note(features: dict[str, Any]) -> str:
    age_days = int(round(float(features.get("account_age_days", 0))))
    senders = int(round(float(features.get("unique_senders", 0))))
    sender_word = "sender" if senders == 1 else "senders"
    return (
        f"Opened {age_days} days ago, paid by only {senders} {sender_word}, and forwards nearly "
        "everything within minutes: this reads like a holder who was told what to do rather than a knowing mule."
    )


def _get_field(obj: Any, *names: str, default: Any = "") -> Any:
    if isinstance(obj, dict):
        for name in names:
            if name in obj and obj[name] is not None:
                return obj[name]
        return default
    for name in names:
        val = getattr(obj, name, None)
        if val is not None:
            return val
    return default


def plan_account(
    account: Any,
    features: dict[str, Any],
    score: float,
    role_on_trail: str,
    reasons: list[dict[str, Any]],
) -> dict[str, Any]:
    tier, tier_label = tier_for(score)
    recommended_action = tier if tier in ACTION_LABELS else "monitor"
    detail = ACTION_DETAIL[recommended_action]

    tag = fairness_tag(account, features)
    note = fairness_note(features) if tag is not None else None

    if tag is not None and tier == "hold":
        recommended_action = "verify"
        detail = f"{ACTION_DETAIL['verify']} A hold on a possibly unwitting holder needs the fairness review first."

    return {
        "account_id": _get_field(account, "id", "account_id"),
        "holder_name": _get_field(account, "holder_name", "name"),
        "bank": _get_field(account, "bank_name", "bank"),
        "account_type": _get_field(account, "account_type", "type"),
        "role_on_trail": role_on_trail,
        "score": round(float(score), 1),
        "tier": tier,
        "tier_label": tier_label,
        "recommended_action": recommended_action,
        "action_label": ACTION_LABELS[recommended_action],
        "action_detail": detail,
        "requires_approval": bool(REQUIRES_APPROVAL[recommended_action]),
        "fairness_tag": tag,
        "fairness_note": note,
        "reasons": reasons,
    }


def rank_nodes(plans: list[dict[str, Any]], tainted: dict[str, float]) -> list[dict[str, Any]]:
    ordered = sorted(
        plans,
        key=lambda p: (
            # Within the same score band, the account holding more of the victim's
            # money comes first, then the account closer to the victim.
            -round(float(p.get("score", 0.0))),
            -float(tainted.get(str(p.get("account_id", "")), 0.0)),
            int(p.get("hop", 9)),
            str(p.get("account_id", "")),
        ),
    )
    ranked: list[dict[str, Any]] = []
    for idx, plan in enumerate(ordered, start=1):
        entry = dict(plan)
        entry["priority"] = idx
        ranked.append(entry)
    return ranked
