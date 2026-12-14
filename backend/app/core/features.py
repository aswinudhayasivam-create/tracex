from __future__ import annotations

import math
from bisect import bisect_right
from datetime import datetime, timedelta
from typing import Any

import pandas as pd
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.models import Account, Transaction

FEATURE_NAMES: list[str] = [
    "in_count",
    "out_count",
    "in_amount",
    "out_amount",
    "unique_senders",
    "unique_receivers",
    "pass_through_ratio",
    "median_hold_minutes",
    "burst_score",
    "fan_out_ratio",
    "round_amount_share",
    "structuring_share",
    "night_share",
    "account_age_days",
    "dormancy_days",
    "retention_ratio",
    "terminal_share",
    "avg_amount",
    "max_amount",
    # Graph context: what kind of accounts this money arrived from. A per-account
    # view cannot tell a mule from an unlucky holder; the neighbours can.
    "inflow_from_flagged_share",
    "inflow_from_new_account_share",
    "min_sender_age_days",
]


def _clean_float(val: Any, decimals: int = 4) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(f) or math.isinf(f):
        return 0.0
    return round(f, decimals)


def _account_age_days(account: Account | None, as_of: datetime) -> float:
    if account is None:
        return 0.0
    if hasattr(account, "age_days") and callable(account.age_days):
        try:
            return max(0.0, _clean_float(account.age_days(as_of)))
        except TypeError:
            return max(0.0, _clean_float(account.age_days()))
    opened_at = getattr(account, "opened_at", None) or getattr(account, "created_at", None)
    if opened_at is None:
        return 0.0
    return max(0.0, _clean_float((as_of - opened_at).total_seconds() / 86400.0))


def _column(model, names):
    for name in names:
        col = getattr(model, name, None)
        if col is not None:
            return col
    raise AttributeError(f"none of {names} present on {model.__name__}")


def _ts_col():
    return _column(Transaction, ("ts", "timestamp", "occurred_at"))


def _src_col():
    return _column(Transaction, ("sender_id", "from_account_id", "source_account_id"))


def _dst_col():
    return _column(Transaction, ("receiver_id", "to_account_id", "target_account_id"))


def _compute_single_account_features(
    account: Account | None,
    as_of: datetime,
    window_start: datetime,
    in_df: pd.DataFrame,
    out_df: pd.DataFrame,
    last_before_ts: datetime | None,
    active_senders_in_window: set[str],
) -> dict[str, float]:
    in_count = int(len(in_df))
    out_count = int(len(out_df))
    in_amount = float(in_df["amount"].sum()) if in_count > 0 else 0.0
    out_amount = float(out_df["amount"].sum()) if out_count > 0 else 0.0

    unique_senders = int(in_df["source"].nunique()) if in_count > 0 else 0
    unique_receivers = int(out_df["target"].nunique()) if out_count > 0 else 0

    if in_amount > 0.0:
        pass_through_ratio = min(1.0, out_amount / in_amount)
        retention_ratio = max(0.0, min(1.0, (in_amount - out_amount) / in_amount))
    else:
        pass_through_ratio = 0.0
        retention_ratio = 0.0

    # median_hold_minutes
    if in_count == 0 or out_count == 0:
        median_hold_minutes = 1440.0
    else:
        in_times = sorted(in_df["ts"].tolist())
        out_times = sorted(out_df["ts"].tolist())
        holds: list[float] = []
        for ot in out_times:
            idx = bisect_right(in_times, ot) - 1
            if idx < 0:
                holds.append(1440.0)
            else:
                diff_mins = max(0.0, (ot - in_times[idx]).total_seconds() / 60.0)
                holds.append(min(1440.0, diff_mins))
        median_hold_minutes = float(pd.Series(holds, dtype="float64").median()) if holds else 1440.0

    # Combined window timestamps and amounts
    all_times: list[datetime] = []
    all_amounts: list[float] = []
    if in_count > 0:
        all_times.extend(in_df["ts"].tolist())
        all_amounts.extend(in_df["amount"].tolist())
    if out_count > 0:
        all_times.extend(out_df["ts"].tolist())
        all_amounts.extend(out_df["amount"].tolist())

    total_tx = len(all_times)
    if total_tx > 0:
        sorted_epoch = sorted(t.timestamp() for t in all_times)
        best_burst = 1
        left = 0
        for right in range(total_tx):
            while sorted_epoch[right] - sorted_epoch[left] > 600.0:
                left += 1
            span = right - left + 1
            if span > best_burst:
                best_burst = span
        burst_score = float(best_burst)

        night_count = sum(1 for t in all_times if 0 <= t.hour < 5)
        night_share = night_count / total_tx

        avg_amount = sum(all_amounts) / total_tx
        max_amount = max(all_amounts)
    else:
        burst_score = 0.0
        night_share = 0.0
        avg_amount = 0.0
        max_amount = 0.0

    fan_out_ratio = unique_receivers / max(1, in_count)

    if out_count > 0:
        out_amts = out_df["amount"]
        round_mask = (out_amts > 0) & ((out_amts % 5000).abs() < 1e-6)
        round_amount_share = float(round_mask.mean())

        struct_mask = (out_amts >= 45000.0) & (out_amts <= 49999.0)
        structuring_share = float(struct_mask.mean())

        if out_amount > 0.0:
            terminal_mask = ~out_df["target"].isin(active_senders_in_window)
            terminal_amt = float(out_df.loc[terminal_mask, "amount"].sum())
            terminal_share = terminal_amt / out_amount
        else:
            terminal_share = 0.0
    else:
        round_amount_share = 0.0
        structuring_share = 0.0
        terminal_share = 0.0

    age_days = _account_age_days(account, as_of)

    if last_before_ts is not None and total_tx > 0:
        first_in_window = min(all_times)
        dormancy_days = max(0.0, (first_in_window - last_before_ts).total_seconds() / 86400.0)
    else:
        dormancy_days = 0.0

    raw = {
        "in_count": float(in_count),
        "out_count": float(out_count),
        "in_amount": in_amount,
        "out_amount": out_amount,
        "unique_senders": float(unique_senders),
        "unique_receivers": float(unique_receivers),
        "pass_through_ratio": pass_through_ratio,
        "median_hold_minutes": median_hold_minutes,
        "burst_score": burst_score,
        "fan_out_ratio": fan_out_ratio,
        "round_amount_share": round_amount_share,
        "structuring_share": structuring_share,
        "night_share": night_share,
        "account_age_days": age_days,
        "dormancy_days": dormancy_days,
        "retention_ratio": retention_ratio,
        "terminal_share": terminal_share,
        "avg_amount": avg_amount,
        "max_amount": max_amount,
    }
    return {k: _clean_float(v) for k, v in raw.items()}


def _upstream_features(db: Session, win_df: pd.DataFrame, account_ids: list[str]) -> pd.DataFrame:
    """How much of each account's inflow came from flagged or freshly opened accounts."""
    cols = ["account_id", "inflow_from_flagged_share", "inflow_from_new_account_share", "min_sender_age_days"]
    if win_df.empty or not account_ids:
        return pd.DataFrame(columns=cols)

    senders = sorted({str(s) for s in win_df["source"].tolist()})
    meta_rows = db.execute(
        select(Account.id, Account.bank_mule_flag, Account.opened_at).where(Account.id.in_(senders))
    ).all()
    meta = {row[0]: (bool(row[1]), row[2]) for row in meta_rows}

    frame = win_df.copy()
    frame["amount"] = pd.to_numeric(frame["amount"], errors="coerce").fillna(0.0)

    flags: list[float] = []
    ages: list[float] = []
    for sender, ts in zip(frame["source"].tolist(), frame["ts"].tolist()):
        flagged, opened = meta.get(str(sender), (False, None))
        flags.append(1.0 if flagged else 0.0)
        if opened is None or ts is None:
            ages.append(9999.0)
        else:
            if opened.tzinfo is not None:
                opened = opened.replace(tzinfo=None)
            if ts.tzinfo is not None:
                ts = ts.replace(tzinfo=None)
            ages.append(max(0.0, (ts - opened).total_seconds() / 86400.0))
    frame["sender_flag"] = flags
    frame["sender_age"] = ages
    frame["flagged_amt"] = frame["amount"] * frame["sender_flag"]
    frame["new_amt"] = frame["amount"] * (frame["sender_age"] < 120).astype(float)

    agg = frame.groupby("target", sort=False).agg(
        in_amount=("amount", "sum"),
        flagged_amt=("flagged_amt", "sum"),
        new_amt=("new_amt", "sum"),
        min_sender_age_days=("sender_age", "min"),
    ).reset_index()

    denom = agg["in_amount"].where(agg["in_amount"] > 0, 1.0)
    agg["inflow_from_flagged_share"] = (agg["flagged_amt"] / denom).clip(0.0, 1.0)
    agg["inflow_from_new_account_share"] = (agg["new_amt"] / denom).clip(0.0, 1.0)
    agg = agg.rename(columns={"target": "account_id"})
    agg = agg[agg["account_id"].isin(set(account_ids))]
    return agg[cols]


def account_features(
    db: Session,
    account_id: str,
    as_of: datetime,
    window_hours: int = 48,
) -> dict[str, float]:
    df = feature_frame(db, as_of=as_of, window_hours=window_hours, account_ids=[account_id])
    if df.empty:
        return {k: 0.0 for k in FEATURE_NAMES}
    row = df.iloc[0]
    return {k: _clean_float(row[k]) for k in FEATURE_NAMES}


def feature_frame(
    db: Session,
    as_of: datetime,
    window_hours: int = 48,
    account_ids: list[str] | None = None,
) -> pd.DataFrame:
    window_start = as_of - timedelta(hours=window_hours)
    ts_col = _ts_col()
    src_col = _src_col()
    dst_col = _dst_col()

    if account_ids is not None:
        ordered_ids = sorted(set(account_ids))
        if not ordered_ids:
            return pd.DataFrame(columns=["account_id", *FEATURE_NAMES])
        acc_rows = list(db.scalars(select(Account).where(Account.id.in_(ordered_ids))).all())
    else:
        acc_rows = list(db.scalars(select(Account).order_by(Account.id.asc())).all())
        ordered_ids = [a.id for a in acc_rows]

    acc_map: dict[str, Account] = {a.id: a for a in acc_rows}

    # Fetch all transactions inside [window_start, as_of] so active_senders_in_window is exact
    win_rows = db.execute(
        select(src_col, dst_col, Transaction.amount, ts_col).where(
            ts_col >= window_start,
            ts_col <= as_of,
        )
    ).all()

    if win_rows:
        win_df = pd.DataFrame(win_rows, columns=["source", "target", "amount", "ts"])
        win_df["amount"] = pd.to_numeric(win_df["amount"], errors="coerce").fillna(0.0)
        active_senders_in_window: set[str] = set(win_df["source"].tolist())
    else:
        win_df = pd.DataFrame(columns=["source", "target", "amount", "ts"])
        active_senders_in_window = set()

    # Last transaction before window_start per target account
    target_set = set(ordered_ids)
    last_before_map: dict[str, datetime] = {}

    if account_ids is not None and len(ordered_ids) <= 200:
        before_out = db.execute(
            select(src_col, func.max(ts_col))
            .where(ts_col < window_start, src_col.in_(ordered_ids))
            .group_by(src_col)
        ).all()
        before_in = db.execute(
            select(dst_col, func.max(ts_col))
            .where(ts_col < window_start, dst_col.in_(ordered_ids))
            .group_by(dst_col)
        ).all()
    else:
        before_out = db.execute(
            select(src_col, func.max(ts_col))
            .where(ts_col < window_start)
            .group_by(src_col)
        ).all()
        before_in = db.execute(
            select(dst_col, func.max(ts_col))
            .where(ts_col < window_start)
            .group_by(dst_col)
        ).all()

    for acc_id, max_ts in before_out:
        if acc_id in target_set and max_ts is not None:
            if acc_id not in last_before_map or max_ts > last_before_map[acc_id]:
                last_before_map[acc_id] = max_ts
    for acc_id, max_ts in before_in:
        if acc_id in target_set and max_ts is not None:
            if acc_id not in last_before_map or max_ts > last_before_map[acc_id]:
                last_before_map[acc_id] = max_ts

    in_groups: dict[str, pd.DataFrame] = (
        {k: grp for k, grp in win_df.groupby("target", sort=False)} if not win_df.empty else {}
    )
    out_groups: dict[str, pd.DataFrame] = (
        {k: grp for k, grp in win_df.groupby("source", sort=False)} if not win_df.empty else {}
    )

    empty_df = pd.DataFrame(columns=["source", "target", "amount", "ts"])
    records: list[dict[str, Any]] = []
    for acc_id in ordered_ids:
        feats = _compute_single_account_features(
            account=acc_map.get(acc_id),
            as_of=as_of,
            window_start=window_start,
            in_df=in_groups.get(acc_id, empty_df),
            out_df=out_groups.get(acc_id, empty_df),
            last_before_ts=last_before_map.get(acc_id),
            active_senders_in_window=active_senders_in_window,
        )
        row = {"account_id": acc_id, **feats}
        records.append(row)

    df = pd.DataFrame(records)
    df = df.merge(_upstream_features(db, win_df, ordered_ids), on="account_id", how="left")
    df = df.reindex(columns=["account_id", *FEATURE_NAMES])
    for col in FEATURE_NAMES:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).round(4)
    return df


def build_training_frame(
    db: Session,
    as_of: datetime,
) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    acc_rows = list(db.scalars(select(Account).order_by(Account.id.asc())).all())
    account_ids = [a.id for a in acc_rows]
    label_map = {a.id: int(bool(getattr(a, "bank_mule_flag", False))) for a in acc_rows}

    df = feature_frame(db, as_of=as_of, window_hours=48, account_ids=account_ids)
    df = df.sort_values("account_id", kind="mergesort").reset_index(drop=True)

    ordered_ids = df["account_id"].tolist()
    X = df[FEATURE_NAMES].copy()
    y = pd.Series([label_map[aid] for aid in ordered_ids], name="label", dtype="int64")
    return X, y, ordered_ids


def trail_features(db: Session, trail: Any) -> dict[str, dict[str, float]]:
    window_end: datetime = trail.totals["window_end"]
    window_start: datetime = trail.totals["window_start"]
    window_hours = max(1, int(round((window_end - window_start).total_seconds() / 3600.0)))
    account_ids = sorted(trail.nodes.keys())
    if not account_ids:
        return {}
    df = feature_frame(db, as_of=window_end, window_hours=window_hours, account_ids=account_ids)
    result: dict[str, dict[str, float]] = {}
    for _, row in df.iterrows():
        aid = str(row["account_id"])
        result[aid] = {k: _clean_float(row[k]) for k in FEATURE_NAMES}
    return result
