"""Trace X — ring discovery engine.

Finds loops of accounts that pass money around a circle and launder it out,
scores each ring on how much it looks like a laundering ring, and turns that
into a takedown plan with per-member actions.

Everything here is deterministic: the same seed always produces the same bank.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import networkx as nx

IST = timezone(timedelta(hours=5, minutes=30))
WINDOW_START = datetime(2026, 11, 10, 0, 0, tzinfo=IST)
WINDOW_END = datetime(2026, 12, 9, 23, 59, tzinfo=IST)
AS_OF = WINDOW_END

# A hop smaller than this is treated as ordinary spending, not ring movement.
RING_EDGE_FLOOR = 25000
# Longest loop worth investigating. Real laundering rings stay short.
MAX_CYCLE_LEN = 9

BANKS = ["Meridian Bank", "Northline Bank", "Kaveri Bank", "Deccan Trust", "Peninsula Bank"]
CITIES = ["Chennai", "Bengaluru", "Coimbatore", "Madurai", "Hyderabad", "Pune", "Kochi", "Vijayawada"]
FIRST = ["Priya", "Suresh", "Divya", "Karthik", "Anjali", "Rahul", "Fathima", "Vinoth", "Deepa", "Arun",
         "Meena", "Ganesh", "Lakshmi", "Prakash", "Nithya", "Sathish", "Rekha", "Mohan", "Kavya", "Ravi",
         "Sneha", "Vikram", "Ishita", "Naveen", "Pooja", "Harish", "Bhavana", "Yogesh", "Charu", "Dinesh"]
LAST = ["Kumar", "Raghavan", "Sundaram", "Iyer", "Menon", "Azeez", "Krishnan", "Devi", "Prakash", "Sharma",
        "Nair", "Reddy", "Pillai", "Bhat", "Rao", "Naidu", "Varma", "Chandran", "Kulkarni", "Desai"]
TRADE = ["Enterprises", "Traders", "Stores", "Agencies", "Services", "Supplies", "Distributors"]
TRADE_FIRST = ["Sri Lakshmi", "Sri Murugan", "Cash Point", "Brightline", "Sundar", "Anand", "Kaveri",
               "Vasan", "Ganesh", "Meenakshi"]


@dataclass
class Account:
    id: str
    holder: str
    kind: str            # individual | business
    bank: str
    city: str
    opened_days_ago: int

    @property
    def opened_at(self) -> datetime:
        return AS_OF - timedelta(days=self.opened_days_ago)


@dataclass
class Transfer:
    source: str
    target: str
    amount: float
    ts: datetime


@dataclass
class Ring:
    ring_id: str
    members: list[str]
    hops: list[tuple[str, str, float, datetime]]
    score: float
    tier: str
    tier_label: str
    checks: list[dict] = field(default_factory=list)
    repeats: int = 1


def _money(amount: float) -> str:
    return f"{round(amount):,}"


class Bank:
    """A deterministic synthetic bank with three planted rings."""

    def __init__(self, seed: int = 20261215, background_accounts: int = 420) -> None:
        self.rng = random.Random(seed)
        self.accounts: dict[str, Account] = {}
        self.transfers: list[Transfer] = []
        self.planted: list[list[str]] = []
        self._build_accounts(background_accounts)
        self._build_background()
        self._plant_rings()
        self.transfers.sort(key=lambda t: t.ts)

    # ---------------------------------------------------------------- accounts
    def _add_account(self, kind: str = "individual", age: int | None = None) -> Account:
        n = len(self.accounts) + 1
        acc_id = f"AX-{1000 + n}"
        if kind == "business":
            holder = f"{self.rng.choice(TRADE_FIRST)} {self.rng.choice(TRADE)}"
        else:
            holder = f"{self.rng.choice(FIRST)} {self.rng.choice(LAST)}"
        acc = Account(
            id=acc_id,
            holder=holder,
            kind=kind,
            bank=self.rng.choice(BANKS),
            city=self.rng.choice(CITIES),
            opened_days_ago=age if age is not None else self.rng.randint(200, 3600),
        )
        self.accounts[acc_id] = acc
        return acc

    def _build_accounts(self, count: int) -> None:
        for _ in range(count):
            kind = "business" if self.rng.random() < 0.12 else "individual"
            self._add_account(kind)

    # --------------------------------------------------------------- transfers
    def _at(self, day: int, hour: int, minute: int) -> datetime:
        return WINDOW_START + timedelta(days=day, hours=hour, minutes=minute)

    def _build_background(self) -> None:
        ids = list(self.accounts)
        for _ in range(2600):
            src, dst = self.rng.sample(ids, 2)
            amount = round(self.rng.uniform(180, 42000), 2)
            day = self.rng.randint(0, 29)
            ts = self._at(day, self.rng.randint(7, 22), self.rng.randint(0, 59))
            self.transfers.append(Transfer(src, dst, amount, ts))

    def _loop(self, members: list[str], amounts: list[float], start_day: int,
              start_minute: int, hop_minutes: int, rounds: int, gap_days: int) -> None:
        for r in range(rounds):
            ts = self._at(start_day + r * gap_days, 10, start_minute + r * 3)
            for i, src in enumerate(members):
                dst = members[(i + 1) % len(members)]
                amount = amounts[i]
                self.transfers.append(Transfer(src, dst, amount, ts))
                ts = ts + timedelta(minutes=hop_minutes + (i % 3))

    def _plant_rings(self) -> None:
        # Ring 1 — a five-account circle that closes three times in ten days.
        r1 = [self._add_account("individual", age=self.rng.randint(45, 90)).id for _ in range(4)]
        r1.append(self._add_account("individual", age=self.rng.randint(38, 70)).id)
        self._loop(r1, [92000, 88000, 84000, 80000, 76000], start_day=2, start_minute=14,
                   hop_minutes=7, rounds=3, gap_days=4)
        for k, amt in enumerate((98000, 94000)):
            src = self.rng.choice([a for a in self.accounts if a not in r1])
            self.transfers.append(Transfer(src, r1[0], amt, self._at(2, 9, 30 + k * 4)))
        cash1 = self._add_account("business", age=self.rng.randint(900, 1800)).id
        for r in range(3):
            self.transfers.append(Transfer(r1[-1], cash1, 74000, self._at(2 + r * 4, 11, 5)))
        self.planted.append(r1)

        # Ring 2 — a nine-account loop with a wide fan and two cash-out legs.
        r2 = []
        for i in range(9):
            # A wide ring is usually a mix: a few fresh accounts and some
            # older ones that were rented or bought.
            age = self.rng.randint(30, 110) if i % 3 == 0 else self.rng.randint(220, 900)
            r2.append(self._add_account("individual", age=age).id)
        self._loop(r2, [140000, 132000, 125000, 119000, 113000, 108000, 103000, 98000, 94000],
                   start_day=5, start_minute=40, hop_minutes=11, rounds=2, gap_days=6)
        for k, amt in enumerate((150000, 145000)):
            src = self.rng.choice([a for a in self.accounts if a not in r2])
            self.transfers.append(Transfer(src, r2[0], amt, self._at(5, 9, 55 + k * 3)))
        cash2 = self._add_account("business", age=self.rng.randint(700, 1500)).id
        cash2b = self._add_account("individual", age=self.rng.randint(80, 200)).id
        for r in range(2):
            self.transfers.append(Transfer(r2[3], cash2, 60000, self._at(5 + r * 6, 13, 20)))
            self.transfers.append(Transfer(r2[6], cash2b, 52000, self._at(5 + r * 6, 13, 45)))
        self.planted.append(r2)

        # Ring 3 — a tight three-account loop in round numbers after dormancy.
        r3 = [self._add_account("individual", age=self.rng.randint(400, 900)).id for _ in range(3)]
        self._loop(r3, [500000, 480000, 460000], start_day=20, start_minute=5,
                   hop_minutes=4, rounds=4, gap_days=2)
        for k, amt in enumerate((520000, 505000)):
            src = self.rng.choice([a for a in self.accounts if a not in r3])
            self.transfers.append(Transfer(src, r3[0], amt, self._at(20, 9, 40 + k * 5)))
        cash3 = self._add_account("business", age=self.rng.randint(800, 1600)).id
        for r in range(4):
            self.transfers.append(Transfer(r3[2], cash3, 440000, self._at(20 + r * 2, 11, 20)))
        self.planted.append(r3)

    # ----------------------------------------------------------------- lookups
    def account(self, acc_id: str) -> Account | None:
        return self.accounts.get(acc_id)

    def transfers_of(self, acc_id: str) -> list[Transfer]:
        return [t for t in self.transfers if acc_id in (t.source, t.target)]


def _cycle_key(members: list[str]) -> str:
    """Rotate a cycle so the same loop always produces the same key."""
    if not members:
        return ""
    start = min(range(len(members)), key=lambda i: members[i])
    rotated = members[start:] + members[:start]
    return ">".join(rotated)


def detect_rings(bank: Bank, min_amount: float = RING_EDGE_FLOOR,
                 max_len: int = MAX_CYCLE_LEN) -> list[Ring]:
    """Find loops of accounts that keep passing money to each other."""
    graph = nx.DiGraph()
    big = [t for t in bank.transfers if t.amount >= min_amount]
    for t in big:
        if graph.has_edge(t.source, t.target):
            graph[t.source][t.target]["amount"] += t.amount
            graph[t.source][t.target]["count"] += 1
        else:
            graph.add_edge(t.source, t.target, amount=t.amount, count=1)

    # A loop we will keep needs every hop to have run at least twice, so a
    # transfer seen once cannot be part of one. Dropping those edges first keeps
    # the cycle search off paths that can only fail the repeat rule.
    one_off = [(u, v) for u, v, d in graph.edges(data=True)
               if d["count"] < 2]
    graph.remove_edges_from(one_off)

    cycles: list[list[str]] = []
    seen: set[str] = set()
    for cycle in nx.simple_cycles(graph, length_bound=max_len):
        if len(cycle) < 3:
            continue
        # A real ring reuses its circle. A path that happens to close once is
        # ordinary business, so every hop must have run at least twice.
        if any(graph[cycle[i]][cycle[(i + 1) % len(cycle)]]["count"] < 2 for i in range(len(cycle))):
            continue
        key = _cycle_key(cycle)
        if key in seen:
            continue
        seen.add(key)
        cycles.append(cycle)

    rings: list[Ring] = []
    for idx, cycle in enumerate(cycles, start=1):
        ring = _build_ring(bank, cycle, idx)
        if ring is not None:
            rings.append(ring)

    rings.sort(key=lambda r: (-r.score, -r.repeats, r.ring_id))
    for i, ring in enumerate(rings, start=1):
        ring.ring_id = f"RX-{i:02d}"
    return rings


def _ring_transfers(bank: Bank, members: list[str]) -> list[Transfer]:
    inside = set(members)
    return [t for t in bank.transfers if t.source in inside and t.target in inside]


# One trip round the circle has to finish inside a day to count as a pass.
PASS_WINDOW = timedelta(hours=24)


def ordered_passes(members: list[str], hops: list[Transfer],
                   window: timedelta = PASS_WINDOW) -> list[list[Transfer]]:
    """Trips round the circle in which every hop happens after the one before.

    Money cannot leave an account before it arrives, so a set of transfers that
    only closes when time is ignored is not a pass. Each transfer is used once.
    The circle has no fixed start, so every starting point is tried.
    """
    size = len(members)
    legs: dict[tuple[str, str], list[Transfer]] = {}
    for t in sorted(hops, key=lambda x: x.ts):
        legs.setdefault((t.source, t.target), []).append(t)

    best: list[list[Transfer]] = []
    for start in range(size):
        route = [(members[(start + i) % size], members[(start + i + 1) % size]) for i in range(size)]
        used: set[int] = set()
        found: list[list[Transfer]] = []
        for first in legs.get(route[0], []):
            trip = [first]
            for leg in route[1:]:
                nxt = next((t for t in legs.get(leg, [])
                            if id(t) not in used and t.ts > trip[-1].ts
                            and t.ts - first.ts <= window), None)
                if nxt is None:
                    break
                trip.append(nxt)
            if len(trip) == size:
                used.update(id(t) for t in trip)
                found.append(trip)
        if len(found) > len(best) or (
            found and len(found) == len(best) and found[0][0].ts < best[0][0].ts
        ):
            best = found
    return best


def _build_ring(bank: Bank, members: list[str], idx: int) -> Ring | None:
    inside = set(members)
    hops_all = sorted(_ring_transfers(bank, members), key=lambda t: t.ts)
    if not hops_all:
        return None

    # The circle repeats only if the money went round, in order, at least twice.
    passes = ordered_passes(members, [t for t in hops_all if t.amount >= RING_EDGE_FLOOR])
    if len(passes) < 2:
        return None
    repeats = len(passes)

    # One representative pass: the earliest complete trip round the circle.
    hops = [(t.source, t.target, t.amount, t.ts) for t in passes[0]]

    total_moved = sum(h[2] for h in hops)
    if total_moved <= 0:
        return None

    checks = _score_ring(bank, members, hops, hops_all, repeats, total_moved)
    score = round(min(100.0, sum(c["points"] for c in checks if c["fired"])), 1)
    tier, tier_label = tier_for(score)
    if tier == "freeze" and not any(c["fired"] for c in checks if c["key"] in CORROBORATING):
        tier, tier_label = "escalate", "Escalate: shape only, nothing corroborates it"

    return Ring(
        ring_id=f"RX-{idx:02d}",
        members=members,
        hops=hops,
        score=score,
        tier=tier,
        tier_label=tier_label,
        checks=checks,
        repeats=repeats,
    )


def _score_ring(bank: Bank, members: list[str], hops: list[tuple], hops_all: list[Transfer],
                repeats: int, total_moved: float) -> list[dict]:
    checks: list[dict] = []

    def add(key: str, label: str, points: int, fired: bool, detail: str) -> None:
        checks.append({"key": key, "label": label, "points": points, "fired": bool(fired), "detail": detail})

    # 1. The circle closes quickly: every hop within 24 hours of the one before.
    span_hours = (hops[-1][3] - hops[0][3]).total_seconds() / 3600 if len(hops) > 1 else 999
    add("closes_fast", "The circle closes inside a day", 20, span_hours <= 24,
        f"the loop takes {span_hours:.1f} hours from first hop to last")

    # 2. Members forward most of what they receive.
    ratios = []
    for acc in members:
        recv = sum(t.amount for t in hops_all if t.target == acc)
        sent = sum(t.amount for t in hops_all if t.source == acc)
        if recv > 0:
            ratios.append(min(1.0, sent / recv))
    avg_ratio = sum(ratios) / len(ratios) if ratios else 0.0
    add("pass_through", "Members pass on almost everything they receive", 18, avg_ratio >= 0.85,
        f"average forwarded share {avg_ratio:.0%}")

    # 3. The circle runs more than once.
    add("repeats", "The same circle runs three times or more", 12, repeats >= 3,
        f"the narrowest hop repeats {repeats} times")

    # 4. Money shrinks a little on each hop, the way a fee would.
    shrink = []
    for i in range(len(hops) - 1):
        a = hops[i][2]
        b = hops[i + 1][2]
        if a > 0:
            shrink.append((a - b) / a)
    avg_shrink = sum(shrink) / len(shrink) if shrink else 0.0
    add("shrinks", "Each hop is smaller than the one before", 10, 0.0 < avg_shrink <= 0.15,
        f"average drop per hop {avg_shrink:.1%}")

    # 5. Members are young accounts.
    young = [m for m in members if bank.accounts[m].opened_days_ago <= 120]
    share = len(young) / len(members)
    add("young_accounts", "Most members opened in the last four months", 15, share >= 0.6,
        f"{len(young)} of {len(members)} members are under 120 days old")

    # 6. Long loops are rarer and more deliberate.
    add("wide_ring", "Five or more accounts in the circle", 8, len(members) >= 5,
        f"{len(members)} accounts in the circle")

    # 7. Round-number hops.
    roundish = [h for h in hops if h[2] % 10000 == 0]
    add("round_amounts", "Hops are round numbers", 7, len(roundish) >= max(1, len(hops) // 2),
        f"{len(roundish)} of {len(hops)} hops are exact multiples of 10,000")

    # 8. Volume large enough to matter.
    add("volume", "The hops add up to more than ten lakh", 10, total_moved >= 1_000_000,
        f"the hops of one pass add up to {_money(total_moved)}")

    return checks


TIERS = [
    (70, "freeze", "Freeze now"),
    (50, "escalate", "Escalate to fraud cell"),
    (30, "watch", "Watch"),
    (0, "ignore", "No action"),
]


def tier_for(score: float) -> tuple[str, str]:
    for floor, key, label in TIERS:
        if score >= floor:
            return key, label
    return "ignore", "No action"


# Freezing money is the one irreversible thing this console asks for, so a score
# made only of shape is not enough for it. Every check about geometry is also
# satisfied by an ordinary payment chain that settles in a circle: four businesses
# paying each other weekly close fast, pass on nearly everything, repeat, shrink
# and move real volume. The checks that are about the accounts and the money
# rather than the shape are the ones that separate a business circle from a
# laundering ring, and at least one of them has to fire before anything freezes.
CORROBORATING = ("young_accounts", "round_amounts")


# ---------------------------------------------------------------- members
ACTION_BY_ROLE = {
    "entry": ("verify", "Verify holder"),
    "relay": ("escalate", "Escalate to fraud cell"),
    "cash-out": ("hold", "Freeze request"),
}


def member_roles(bank: Bank, ring: Ring) -> list[dict]:
    """Classify each member by where the money enters and leaves the circle."""
    inside = set(ring.members)
    rows: list[dict] = []
    for acc_id in ring.members:
        acc = bank.accounts[acc_id]
        ring_in = sum(t.amount for t in bank.transfers if t.target == acc_id and t.source in inside)
        ring_out = sum(t.amount for t in bank.transfers if t.source == acc_id and t.target in inside)
        outside_in = sum(t.amount for t in bank.transfers
                         if t.target == acc_id and t.source not in inside)
        outside_out = sum(t.amount for t in bank.transfers
                          if t.source == acc_id and t.target not in inside)

        if outside_out > 0 and outside_out >= ring_out * 0.5:
            role = "cash-out"
        elif outside_in > 0 and outside_in >= ring_in * 0.5:
            role = "entry"
        else:
            role = "relay"

        action, action_label = ACTION_BY_ROLE[role]
        # A plan never asks for more than the ring's own tier allows.
        if action == "hold" and ring.tier != "freeze":
            action, action_label = "escalate", "Escalate to fraud cell"
        rows.append({
            "account_id": acc_id,
            "holder": acc.holder,
            "kind": acc.kind,
            "bank": acc.bank,
            "city": acc.city,
            "age_days": acc.opened_days_ago,
            "role": role,
            "ring_in": round(ring_in, 2),
            "ring_out": round(ring_out, 2),
            "outside_in": round(outside_in, 2),
            "outside_out": round(outside_out, 2),
            "action": action,
            "action_label": action_label,
            "needs_approval": action == "hold",
        })
    return rows

