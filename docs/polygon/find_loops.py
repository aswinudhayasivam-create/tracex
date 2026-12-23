"""Find repeated loops in a slice of Polygon USDC transfers.

Reads edges.json (written by fetch_transfers.py, floor already applied per
transfer), and reports the simple cycles of 3 to 9 accounts in which every hop
ran at least twice. The zero address is dropped, because a mint or a burn is not
a counterparty. A failed contract-code lookup stops the run rather than guessing.

Each repeated loop is then put through the engine's own `ordered_passes`, using
block number and log index as the clock, to count trips that run forward in time.

A repeated loop is a repeated loop, not a claim about laundering.
"""
import collections
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

import networkx as nx

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "radar"))
from app.engine import Transfer, ordered_passes  # noqa: E402

RPC = "https://polygon-bor-rpc.publicnode.com"
MAX_LEN = 9
ZERO = "0x" + "0" * 40


def rpc(method, params, tries=3):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(RPC, data=body, headers={"content-type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as res:
                out = json.loads(res.read())
            if "result" in out:
                return out["result"]
            last = out.get("error")
        except Exception as exc:
            last = exc
    raise SystemExit("node call failed (%s): nothing written" % (last,))


def clock(block, log):
    """Two seconds a block; the log index orders transfers inside one block."""
    return datetime(2020, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=2 * block, microseconds=log)


def trips_in_time_order(cycle, moves):
    """How many trips round this circle run forward in time.

    moves are [source, target, value, block, log_index]. Block number and log
    index stand in for a clock, so a hop that only closes when time is ignored
    does not count.
    """
    inside = set(cycle)
    transfers = [Transfer(u, v, int(value) / 1e6, clock(block, log))
                 for u, v, value, block, log in moves]
    return len(ordered_passes(cycle, [t for t in transfers if t.source in inside and t.target in inside]))


def main():
    data = json.load(open("edges.json"))
    edges = [(u, v, c) for u, v, c, _ in data["edges"] if u != ZERO and v != ZERO]

    graph = nx.DiGraph()
    counts = collections.Counter()
    for u, v, c in edges:
        graph.add_edge(u, v)
        counts[(u, v)] += c

    def repeated(cycle):
        n = len(cycle)
        return all(counts[(cycle[i], cycle[(i + 1) % n])] >= 2 for i in range(n))

    candidates = [c for c in nx.simple_cycles(graph, length_bound=MAX_LEN)
                  if 3 <= len(c) <= MAX_LEN]
    loops = [c for c in candidates if repeated(c)]
    loops.sort(key=lambda c: (-min(counts[(c[i], c[(i + 1) % len(c)])] for i in range(len(c))),
                              len(c), c))

    passes = [trips_in_time_order(c, data["moves"]) for c in loops]

    addresses = sorted({a for c in loops for a in c})
    kind = {}
    for a in addresses:
        code = rpc("eth_getCode", [a, "latest"])
        if code is None:
            raise SystemExit("could not read the code at %s: nothing written" % a)
        kind[a] = "contract" if code != "0x" else "eoa"

    out = {
        "chain": "polygon",
        "token": "USDC (0x3c499c542cef5e3811e1192ce70d8cc03d5c3359)",
        "blocks": {"count": data["blocks"], "from": data["from"], "to": data["to"], "tip_at_run": data["tip"]},
        "floor_usdc": data.get("floor_usdc", 285),
        "floor_applied_to": "each transfer",
        "logs": data.get("logs"),
        "self_transfers_dropped": data.get("self_transfers"),
        "transfers_kept": data.get("transfers_kept"),
        "edges_before_dropping_zero_address": data["distinct_edges"],
        "addresses_in_slice": data["distinct_addresses"],
        "edges_kept": len(edges),
        "candidate_loops": len(candidates),
        "loops_every_hop_repeated": len(loops),
        "loops_in_time_order": sum(1 for n in passes if n >= 2),
        "addresses_in_loops": len(addresses),
        "addresses_with_code": sum(1 for v in kind.values() if v == "contract"),
        "loops": [
            {
                "accounts": c,
                "length": len(c),
                "min_repeat": min(counts[(c[i], c[(i + 1) % len(c)])] for i in range(len(c))),
                "ordered_passes": n,
                "members_with_code": sum(1 for a in c if kind[a] == "contract"),
            }
            for c, n in zip(loops, passes)
        ],
        "addresses": kind,
        "note": "A repeated loop is a repeated loop. These are not confirmed as laundering.",
    }
    with open("loops.json.tmp", "w") as handle:
        json.dump(out, handle, indent=2)
    os.replace("loops.json.tmp", "loops.json")
    print("candidates", len(candidates), "repeated", len(loops),
          "in time order", out["loops_in_time_order"],
          "addresses", len(addresses), "with code", out["addresses_with_code"],
          "edges", len(edges))


if __name__ == "__main__":
    main()
