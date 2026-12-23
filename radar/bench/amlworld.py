"""Score the loop rule against IBM's labelled AMLworld data.

    python bench/amlworld.py HI-Small_Trans.csv HI-Small_Patterns.txt

Download both files from the dataset's Kaggle page (free account needed). Runs
the rule twice: loops seen once, then loops seen at least twice. Prints a table
to paste into the README, whatever it says.
"""
import csv
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.loops import Index, Move, loops_through  # noqa: E402

WINDOW = 3 * 24 * 60      # minutes allowed for one trip round
MAX_LEN = 6               # longer loops cost far more to search
SECONDS = 0.05            # per account
HUB = 50


def parse(row):
    when = datetime.strptime(row[0], "%Y/%m/%d %H:%M")
    # Bank codes appear with and without leading zeros in the two files.
    src, dst = row[1].lstrip("0") + ":" + row[2], row[3].lstrip("0") + ":" + row[4]
    return when.timestamp() / 60, src, dst, float(row[7]), row[10].strip() == "1"


def load(path):
    moves, bad = [], set()
    with open(path, newline="") as handle:
        rows = csv.reader(handle)
        next(rows)
        parsed = sorted((parse(r) for r in rows), key=lambda r: r[0])
    for n, (clock, src, dst, amount, laundering) in enumerate(parsed):
        if laundering:
            bad.add(n)
        moves.append(Move(src, dst, amount, n, clock, str(n)))
    return moves, bad


def cycle_keys(path):
    keys, inside = set(), False
    with open(path) as handle:
        for line in handle:
            if line.startswith("BEGIN"):
                inside = "- CYCLE" in line
            elif line.startswith("END"):
                inside = False
            elif inside and line.strip():
                clock, src, dst, amount, _ = parse(line.strip().split(","))
                keys.add((clock, src, dst, amount))
    return keys


def run(moves, min_passes):
    index = Index(moves, min_moves=min_passes)
    flagged, unfinished, done = set(), 0, 0
    todo = [a for a in index.out if index.into.get(a)]
    for wallet in todo:
        done += 1
        found = loops_through(index, wallet, WINDOW, MAX_LEN, min_passes, SECONDS, HUB)
        unfinished += not found["complete"]
        flagged |= {m.order for x in found["loops"] for trip in x["passes"] for m in trip}
        if done % 20000 == 0:
            print(f"  {done} of {len(todo)} accounts", file=sys.stderr)
    return flagged, unfinished, len(todo)


def main():
    moves, bad = load(sys.argv[1])
    wanted = cycle_keys(sys.argv[2])
    cycles = {m.order for m in moves if (m.clock, m.src, m.dst, m.amount) in wanted}
    print(f"{len(moves)} transfers, {len(bad)} labelled laundering, {len(cycles)} in labelled cycles")
    print(f"If you flagged at random, precision would be {len(bad) / len(moves):.2%}\n")
    print("| Rule | Flagged | Precision | Recall, all laundering | Recall, cycles | Accounts not finished |")
    print("|---|---|---|---|---|---|")
    for name, n in (("Loop seen once", 1), ("Loop seen twice or more", 2)):
        flagged, unfinished, total = run(moves, n)
        hit = len(flagged & bad)
        print(f"| {name} | {len(flagged)} | {hit / max(1, len(flagged)):.1%} | {hit / max(1, len(bad)):.1%} "
              f"| {len(flagged & cycles) / max(1, len(cycles)):.1%} | {unfinished} of {total} |")


if __name__ == "__main__":
    main()
