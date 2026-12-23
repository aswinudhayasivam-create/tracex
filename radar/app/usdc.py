"""Read a block range of USDC transfers into the console.

    python -m app.usdc 99555572 99556572      (run from radar/)

Writes data/polygon_slice.json. Commit that file: the demo then works even if
the public node is slow or down on the day.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

from app.loops import Index, Move, all_loops

RPC = os.environ.get("TRACEX_POLYGON_RPC", "https://polygon-bor-rpc.publicnode.com")
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x" + "0" * 40
FLOOR = 285                      # USDC, applied to every transfer
CHUNK = 100                      # blocks per request
WINDOW = 43_200                  # about a day of two-second blocks
SLICE = "data/polygon_slice.json"


def rpc(method: str, params: list, tries: int = 4):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    error = "no answer"
    for n in range(tries):
        try:
            req = urllib.request.Request(RPC, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as res:
                out = json.loads(res.read())
            if "result" in out:
                return out["result"]
            error = str(out.get("error"))
        except (OSError, ValueError) as exc:
            error = str(exc)
        time.sleep(1 + n)
    raise SystemExit(f"{method} failed: {error}. Nothing was written.")


def fetch(start: int, end: int) -> tuple[list[list], int]:
    rows, logs = [], 0
    for low in range(start, end + 1, CHUNK):
        found = rpc("eth_getLogs", [{"fromBlock": hex(low), "toBlock": hex(min(low + CHUNK - 1, end)),
                                     "address": USDC, "topics": [TRANSFER]}])
        logs += len(found)
        for log in found:
            src, dst = "0x" + log["topics"][1][-40:], "0x" + log["topics"][2][-40:]
            usdc = int(log["data"], 16) / 1e6
            if usdc >= FLOOR and src != dst and ZERO not in (src, dst):
                rows.append([src, dst, usdc, int(log["blockNumber"], 16),
                             int(log["logIndex"], 16), log["transactionHash"]])
    return rows, logs


def moves_from(rows: list[list]) -> list[Move]:
    """Order inside a block matters: the log index says which transfer came first."""
    return [Move(s, d, amount, block * 100_000 + log, block, tx) for s, d, amount, block, log, tx in rows]


def main() -> None:
    start, end = int(sys.argv[1]), int(sys.argv[2])
    rows, logs = fetch(start, end)
    result = all_loops(Index(moves_from(rows)), WINDOW, seconds=120)
    members = sorted({a for loop in result["loops"] for a in loop["route"]})
    kinds = {a: "eoa" if rpc("eth_getCode", [a, "latest"]) in ("0x", None) else "contract" for a in members}
    with open(SLICE, "w", encoding="utf-8") as out:
        json.dump({"chain": "Polygon", "token": "USDC", "from_block": start, "to_block": end,
                   "transfers_read": logs, "floor_usdc": FLOOR, "kinds": kinds, "rows": rows}, out)
    print(f"{logs} transfers read, {len(rows)} at or above {FLOOR} USDC, "
          f"{len(result['loops'])} time-ordered repeating loops, search complete: {result['complete']}")


if __name__ == "__main__":
    main()
