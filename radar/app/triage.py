"""Bot or ring? Plain rules that say why a loop should not be frozen on sight.

None of these proves a loop is innocent, and a launderer can use a script too.
They only stop the console from saying "Freeze now" about a pattern that
ordinary software produces.
"""
from __future__ import annotations

from statistics import median

MANY_PASSES = 6      # fewer than this is too few to call a rhythm
QUICK_GAP = 10       # minutes between passes


def runs_like_a_bot(starts_in_minutes: list[float]) -> bool:
    """Many passes, one after another, faster than a person would send them."""
    starts = sorted(starts_in_minutes)
    if len(starts) < MANY_PASSES:
        return False
    return median(b - a for a, b in zip(starts, starts[1:])) <= QUICK_GAP


def triage(route: list[str], passes: list, kinds: dict, labels: dict,
           two_way: bool, minutes_per_tick: float) -> dict:
    """The first reason that applies becomes the verdict. All reasons are listed."""
    reasons = []
    atomic = sum(1 for trip in passes if trip[0].tx and len({m.tx for m in trip}) == 1)
    if atomic * 2 > len(passes):
        reasons.append(("Automatic swap", f"{atomic} of {len(passes)} passes happened inside one transaction"))
    # A router or bridge is shared plumbing. A treasury is somebody's own account,
    # so its name tag says who is in the loop, not why the loop happens.
    named = [labels[a]["name"] for a in route
             if a in labels and labels[a].get("kind") in ("router", "bridge", "mint_burn")]
    if named:
        reasons.append(("Known infrastructure", "contains " + ", ".join(named)))
    if runs_like_a_bot([t[0].clock * minutes_per_tick for t in passes]):
        reasons.append(("Runs like a bot", f"{len(passes)} passes, one straight after another"))
    if two_way:
        reasons.append(("Runs both ways", "the same accounts also loop in the other direction"))
    code = [a for a in route if kinds.get(a) == "contract" and a not in labels]
    if code:
        reasons.append(("Needs identification", f"{len(code)} contract(s) nobody has named"))
    owners = [labels[a]["name"] for a in route if a in labels and labels[a]["name"] not in named]
    if owners:
        reasons.append(("Needs identification", "includes " + ", ".join(owners) + ", which does not explain the loop"))
    unknown = [a for a in route if a not in kinds and a not in labels]
    if unknown:
        reasons.append(("Needs identification", f"{len(unknown)} account(s) not looked up yet"))
    if not reasons:
        reasons.append(("Review first", "plain accounts, in order, more than once, with no innocent sign found"))
    return {"verdict": reasons[0][0], "reasons": [{"sign": a, "why": b} for a, b in reasons]}


def chain_checks(route: list[str], passes: list) -> list[dict]:
    """The eight checks on chain data. Three need facts a chain does not hold."""
    trip = passes[0]
    amounts = [m.amount for m in trip]
    drops = [(a - b) / a for a, b in zip(amounts, amounts[1:]) if a > 0]
    kept = [min(1.0, b / a) for a, b in zip(amounts, amounts[1:]) if a > 0]
    drop = sum(drops) / len(drops)
    rows = [
        ("The circle closes inside a day", 20, True),
        ("Members pass on almost everything they receive", 18, sum(kept) / len(kept) >= 0.85),
        ("Most members opened in the last four months", 15, None),
        ("The same circle runs three times or more", 12, len(passes) >= 3),
        ("Each hop is smaller than the one before", 10, 0 < drop <= 0.15),
        ("More than ten lakh moved around the circle", 10, None),
        ("Five or more accounts in the circle", 8, len(route) >= 5),
        ("Hops are round numbers", 7, None),
    ]
    return [{"label": a, "points": p,
             "state": "not available" if f is None else ("fired" if f else "missed")} for a, p, f in rows]
