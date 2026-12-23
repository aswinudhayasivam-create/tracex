"""Time-ordered loop search, shared by the chain view and the benchmark.

A move is one transfer. `order` says which came first, `clock` measures the gap
between them (block number on a chain, minutes in a bank file).
"""
from __future__ import annotations

import time
from bisect import bisect_right
from collections import defaultdict, deque
from typing import NamedTuple

import networkx as nx


class Move(NamedTuple):
    src: str
    dst: str
    amount: float
    order: int
    clock: float
    tx: str = ""


class Index:
    """Account pairs that moved money at least `min_moves` times."""

    def __init__(self, moves, min_moves: int = 2) -> None:
        pairs = defaultdict(list)
        for m in moves:
            if m.src != m.dst:
                pairs[(m.src, m.dst)].append(m)
        self.pairs = {}
        self.out, self.into = defaultdict(list), defaultdict(list)
        for (a, b), found in pairs.items():
            if len(found) < min_moves:
                continue
            found.sort(key=lambda m: m.order)
            self.pairs[(a, b)] = (found, [m.order for m in found])
            self.out[a].append(b)
            self.into[b].append(a)


def passes_of(index: Index, route: list[str], window: float) -> list[list[Move]]:
    """Trips round the route in time order, each inside the window, each move used once."""
    size, best = len(route), []
    for start in range(size):
        legs = [index.pairs[(route[(start + i) % size], route[(start + i + 1) % size])]
                for i in range(size)]
        nxt, found = [0] * size, []
        for first in legs[0][0]:
            trip, took = [first], [0]
            for n in range(1, size):
                moves, orders = legs[n]
                k = max(nxt[n], bisect_right(orders, trip[-1].order))
                if k >= len(moves) or moves[k].clock - first.clock > window:
                    break
                trip.append(moves[k])
                took.append(k)
            if len(trip) == size:
                found.append(trip)
                for n in range(1, size):
                    nxt[n] = took[n] + 1
        if len(found) > len(best):
            best = found
    return best


def loops_through(index: Index, wallet: str, window: float, max_len: int = 9,
                  min_passes: int = 2, seconds: float = 2.0, hub: int = 50) -> dict:
    """Every repeating loop that contains one wallet.

    1. Walk backwards from the wallet to learn how far each account is from it.
    2. Walk forwards, dropping any path that cannot get back in time or in order.
    Accounts with more than `hub` partners (exchanges, routers) are not walked
    through, and that makes the answer incomplete too: a loop that closes through
    a hub is not found. Short loops are searched first, so if the clock runs out
    the answer still holds for every loop up to `searched_to` accounts long.
    Nobody should read an unfinished search as an all-clear.
    """
    stop, searched_to, hubs = time.monotonic() + seconds, max_len, set()

    def big(a):
        return a != wallet and (len(index.out[a]) > hub or len(index.into[a]) > hub)

    away, queue = {wallet: 0}, deque([wallet])
    while queue:
        at = queue.popleft()
        if away[at] == max_len - 1:
            continue
        for prev in index.into.get(at, ()):
            if prev in away:
                continue
            if big(prev):
                hubs.add(prev)
                continue
            away[prev] = away[at] + 1
            queue.append(prev)

    loops, line = [], deque([((wallet,), -1)])
    while line:
        route, reached = line.popleft()
        if time.monotonic() > stop:
            searched_to = len(route) - 1
            break
        for to in index.out.get(route[-1], ()):
            if to == wallet:
                if len(route) >= 3:
                    trips = passes_of(index, list(route), window)
                    if len(trips) >= min_passes:
                        loops.append({"route": list(route), "passes": trips})
                continue
            if to in route or to not in away or len(route) + away[to] > max_len:
                continue
            orders = index.pairs[(route[-1], to)][1]
            k = bisect_right(orders, reached)
            if k < len(orders):
                line.append((route + (to,), orders[k]))
    # A skipped hub is a hole in the search, so the answer is not complete either.
    return {"loops": loops, "complete": searched_to == max_len and not hubs,
            "searched_to": searched_to, "hubs_skipped": sorted(hubs)}


def all_loops(index: Index, window: float, max_len: int = 9, min_passes: int = 2,
              seconds: float = 30.0) -> dict:
    """Every repeating loop in the slice. Only connected clusters are searched."""
    stop, loops = time.monotonic() + seconds, []
    graph = nx.DiGraph(list(index.pairs))
    for part in nx.strongly_connected_components(graph):
        if len(part) < 3:
            continue
        for route in nx.simple_cycles(graph.subgraph(part), length_bound=max_len):
            if time.monotonic() > stop:
                return {"loops": loops, "complete": False}
            if len(route) >= 3:
                trips = passes_of(index, route, window)
                if len(trips) >= min_passes:
                    loops.append({"route": route, "passes": trips})
    return {"loops": loops, "complete": True}
