"""How long does one deposit check take as the data grows?  python bench/timing.py

Made-up transfers with a few very busy accounts, as on a real chain, plus one
planted loop that must be found every time.
"""
import os
import random
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.loops import Index, Move, loops_through  # noqa: E402


def made_up(count, rng):
    people = max(100, count // 5)
    weights = [1 / (n + 10) ** 0.9 for n in range(people)]
    src, dst = rng.choices(range(people), weights, k=count), rng.choices(range(people), weights, k=count)
    moves = [Move(f"a{s}", f"a{d}", 500, n, n * 43200 / count) for n, (s, d) in enumerate(zip(src, dst))]
    ring = [f"ring{n}" for n in range(5)]
    for trip in range(3):
        for n in range(5):
            at = 1000 + trip * 5000 + n * 10
            moves.append(Move(ring[n], ring[(n + 1) % 5], 500, count + trip * 5 + n, at))
    return moves


def main():
    print("| Transfers | Build index | Typical check | Slowest checked | Wallets checked | Finished, all lengths | Finished, up to 4 accounts | Planted loop found |")
    print("|---|---|---|---|---|---|---|---|")
    for count in (10_000, 100_000, 1_000_000):
        rng = random.Random(7)
        moves = made_up(count, rng)
        t = time.perf_counter()
        index = Index(moves)
        build = time.perf_counter() - t
        active = sorted(a for a in index.out if index.into.get(a) and not a.startswith("ring"))
        took, full, short = [], 0, 0
        for wallet in rng.sample(active, min(200, len(active))):
            t = time.perf_counter()
            to = loops_through(index, wallet, 43200)["searched_to"]
            took.append(time.perf_counter() - t)
            full += to == 9
            short += to >= 4
        ok = len(loops_through(index, "ring2", 43200)["loops"]) == 1
        print(f"| {count:,} | {build:.2f} s | {statistics.median(took) * 1000:.1f} ms "
              f"| {max(took) * 1000:.0f} ms | {len(took)} | {full} of {len(took)} | {short} of {len(took)} | {'yes' if ok else 'NO'} |", flush=True)


if __name__ == "__main__":
    main()
