"""Fetch USDC transfers for a fixed block range and write edges.json.

    python fetch_transfers.py 99555572 99556572

The floor is applied to each transfer, not to the total a pair moved: a
thousand dust transfers that add up to 300 USDC are not one large transfer, and
the engine applies its floor per transfer. Self-transfers are dropped. A failed
call stops the run instead of quietly leaving a hole in the slice.
"""
import collections
import json
import os
import sys
import time
import urllib.request

RPC = "https://polygon-bor-rpc.publicnode.com"
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
FLOOR_USDC = 285
CHUNK = 100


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
        time.sleep(1)
    raise SystemExit("node call failed (%s): nothing written" % (last,))


def main():
    if len(sys.argv) == 3:
        start, end = int(sys.argv[1]), int(sys.argv[2])
    else:
        end = int(rpc("eth_blockNumber", []), 16)
        start = end - 1000
    print("blocks", start, "to", end)

    floor = FLOOR_USDC * 10**6
    logs = []
    block = start
    while block <= end:
        high = min(block + CHUNK - 1, end)
        logs += rpc("eth_getLogs", [{"fromBlock": hex(block), "toBlock": hex(high),
                                     "address": USDC, "topics": [TRANSFER]}])
        block = high + 1

    counts = collections.Counter()
    amounts = collections.Counter()
    self_transfers = 0
    kept = 0
    moves = []
    for entry in logs:
        topics = entry.get("topics") or []
        if len(topics) < 3:
            raise SystemExit("a log came back without both addresses: nothing written")
        source = "0x" + topics[1][-40:]
        target = "0x" + topics[2][-40:]
        try:
            value = int(entry["data"], 16)
        except (TypeError, ValueError):
            raise SystemExit("a log came back with an unreadable amount: nothing written")
        if source == target:
            self_transfers += 1
            continue
        if value < floor:
            continue
        kept += 1
        counts[(source, target)] += 1
        amounts[(source, target)] += value
        # Block and log index say which transfer came first.
        moves.append([source, target, str(value), int(entry["blockNumber"], 16), int(entry["logIndex"], 16)])

    print("logs", len(logs), "self transfers", self_transfers,
          "transfers at or above the floor", kept,
          "edges", len(counts), "addresses", len({a for e in counts for a in e}))
    # Write to a temporary file and swap it in, so a failed run can never leave
    # a half-written slice behind for find_loops.py to read as if it were real.
    with open("edges.json.tmp", "w") as handle:
        json.dump(
            {"from": start, "to": end, "tip": end, "blocks": end - start + 1, "floor": "per transfer",
             "floor_usdc": FLOOR_USDC, "logs": len(logs), "self_transfers": self_transfers,
             "transfers_kept": kept,
             "distinct_edges": len(counts), "distinct_addresses": len({a for e in counts for a in e}),
             "moves": moves,
             "edges": [[u, v, c, str(amounts[(u, v)])] for (u, v), c in counts.items()]},
            handle,
        )
    os.replace("edges.json.tmp", "edges.json")


if __name__ == "__main__":
    main()
