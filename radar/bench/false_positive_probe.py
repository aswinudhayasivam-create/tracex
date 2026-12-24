"""False positives: do ordinary circular payment chains get frozen?

Run from radar/:  python bench/false_positive_probe.py

Three sets, kept separate on purpose.

1. Design set: ten circles of four businesses, accounts opened 900 days ago,
   settling weekly for three weeks, amounts drifting down 2% a hop. These are the
   circles that were used to write the freeze rule, so a good result here shows
   the rule does what it was built to do and nothing more.
2. Holdout: a different bank seed and twelve circles of varied size, timing and amount,
   built after the rule and never used to design it.
3. Variations: two ordinary patterns, businesses paying round amounts and
   businesses opened 60 days ago.

A frozen circle is one the console would ask a human to freeze. An escalated
circle is still surfaced; it just does not freeze.
"""
import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.engine import Bank, Transfer, detect_rings  # noqa: E402


def add_circle(bank, members, size, passes, gap_days, base, drift, round_to, start):
    for k in range(passes):
        for hop in range(size):
            amount = base * (1 + drift * hop) - k * 1_000
            if round_to:
                amount = round(amount / round_to) * round_to
            at = bank._at(start + gap_days * k, 10, 0) + timedelta(minutes=5 * hop)
            bank.transfers.append(Transfer(members[hop], members[(hop + 1) % size], amount, at))


def measure(label, seed, specs):
    bank = Bank(seed=seed)
    circles = []
    for c, (size, passes, gap, base, drift, age, round_to) in enumerate(specs):
        members = [bank._add_account("business", age=age).id for _ in range(size)]
        add_circle(bank, members, size, passes, gap, base, drift, round_to, start=2 + c)
        circles.append(set(members))
    bank.transfers.sort(key=lambda t: t.ts)
    rings = {frozenset(r.members): r for r in detect_rings(bank)}
    found = [rings[frozenset(m)] for m in circles if frozenset(m) in rings]
    frozen = [r for r in found if r.tier == "freeze"]
    planted = [frozenset(p) for p in bank.planted]
    p_found = [rings[p] for p in planted if p in rings]
    print(f"{label}: innocent found {len(found)} of {len(specs)}, frozen {len(frozen)} of {len(specs)}"
          f" | planted found {len(p_found)} of {len(planted)}, frozen "
          f"{sum(1 for r in p_found if r.tier == 'freeze')} of {len(planted)}")
    for r in frozen:
        print("   frozen:", r.ring_id, r.score, [c["key"] for c in r.checks if c["fired"]])


DESIGN = [(4, 3, 7, 487_350 + i * 1_137, -0.02, 900, None) for i in range(10)]

HOLDOUT = [
    (3, 6, 7, 312_480, +0.01, 200, None),
    (3, 6, 7, 500_000, +0.01, 1500, 100_000),
    (5, 4, 10, 875_300, -0.03, 600, None),
    (4, 5, 14, 1_240_000, +0.00, 400, None),
    (6, 3, 21, 640_750, -0.01, 300, None),
    (4, 6, 5, 1_000_000, +0.00, 800, 100_000),
    (3, 3, 30, 2_100_000, -0.05, 2000, None),
    (5, 6, 3, 455_125, +0.02, 100, None),
    (4, 4, 12, 720_000, -0.02, 900, None),
    (6, 5, 9, 980_640, +0.01, 1200, None),
    (3, 5, 6, 1_500_000, +0.00, 250, 100_000),
    (5, 3, 28, 366_900, -0.04, 700, None),
]

ROUND_AMOUNTS = [(4, 3, 7, 487_350 + i * 1_137, -0.02, 900, 50_000) for i in range(10)]
NEW_BUSINESSES = [(4, 3, 7, 487_350 + i * 1_137, -0.02, 60, None) for i in range(10)]

if __name__ == "__main__":
    measure("design (used to write the rule)", 20261215, DESIGN)
    measure("holdout (never used to design it)", 20261224, HOLDOUT)
    measure("variation: round amounts, old accounts", 20261215, ROUND_AMOUNTS)
    measure("variation: opened 60 days ago", 20261215, NEW_BUSINESSES)
