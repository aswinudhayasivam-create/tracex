"""Fetch USDC transfers for a fixed block range and write edges.json.

    python fetch_transfers.py 99555572 99556572

Counts how often each address-to-address transfer happened, and the total
amount moved on it. Self-transfers are dropped. Nothing is scored here.
"""
import collections
import json
import sys
import time
import urllib.request

RPC = "https://polygon-bor-rpc.publicnode.com"
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CHUNK = 100


def rpc(method, params, tries=3):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    for _ in range(tries):
        try:
            req = urllib.request.Request(RPC, data=body, headers={"content-type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as res:
                out = json.loads(res.read())
            if "result" in out:
                return out["result"]
        except Exception:
            pass
        time.sleep(1)
    return None


def main():
    if len(sys.argv) == 3:
        start, end = int(sys.argv[1]), int(sys.argv[2])
    else:
        end = int(rpc("eth_blockNumber", []), 16)
        start = end - 1000
    print("blocks", start, "to", end)

    logs = []
    block = start
    while block <= end:
        high = min(block + CHUNK - 1, end)
        found = rpc("eth_getLogs", [{"fromBlock": hex(block), "toBlock": hex(high),
                                     "address": USDC, "topics": [TRANSFER]}])
        if found is None:
            print("chunk failed at", block)
        else:
            logs += found
        block = high + 1

    counts = collections.Counter()
    amounts = collections.Counter()
    self_transfers = 0
    for entry in logs:
        topics = entry["topics"]
        if len(topics) < 3:
            continue
        source = "0x" + topics[1][-40:]
        target = "0x" + topics[2][-40:]
        try:
            value = int(entry["data"], 16)
        except (TypeError, ValueError):
            continue
        if source == target:
            self_transfers += 1
            continue
        counts[(source, target)] += 1
        amounts[(source, target)] += value

    print("logs", len(logs), "self transfers", self_transfers,
          "edges", len(counts), "addresses", len({a for e in counts for a in e}))
    json.dump(
        {"tip": end, "blocks": end - start + 1,
         "edges": [[u, v, c, str(amounts[(u, v)])] for (u, v), c in counts.items()]},
        open("edges.json", "w"),
    )


if __name__ == "__main__":
    main()
