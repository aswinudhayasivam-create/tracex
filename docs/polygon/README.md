# The Polygon run

One read of real chain data, kept here so the numbers in the top-level README can
be checked rather than believed. This file was corrected on 23 December 2026: the
first version applied the 285 USDC floor to the total each address pair moved,
not to each transfer. The engine applies its floor per transfer, so that version
measured a different thing. The numbers below are the per-transfer result.

## What was read

- Chain: Polygon mainnet.
- Token: native USDC, `0x3c499c542cef5e3811e1192ce70d8cc03d5c3359`.
- Event: `Transfer(address,address,uint256)`.
- Blocks: 99555572 to 99556572 inclusive, 1,001 blocks, about 33 minutes of
  chain time. The tip when the run started was 99556572.
- 15,221 Transfer logs. Eight were self-transfers (`from == to`) and were
  dropped.
- The floor of 285 USDC is applied to **each transfer**, as the engine applies
  it. 1,157 transfers clear it, forming 744 address-to-address edges over 713
  addresses. Dropping edges touching the zero address leaves 731 edges.

## What was found

From those 731 edges:

- 55 candidate loops of 3 to 9 accounts.
- **1 loop in which every hop ran at least twice.**
- 3 addresses: one contract, two plain accounts.

The one loop is `0xdc5634cb…09ac6d78e2` → `0x64cc17dd…73a25d539` →
`0x2b0ec433…bb483e71b` → back, and it repeats three times.

## What the labels say

`0xdc5634cb…` carries a public name tag on PolygonScan, read on 23 December
2026: **DTR: Treasury**. So the only repeated loop in this slice runs through a
named treasury address. It is marked `explained_by_routing` in `loops.json`.

**No loop in this slice survives as unexplained.** That is the honest result and
it is a smaller result than the one this directory first published.

## What this does not show

**The repeat rule here is not the engine's rule.** `find_loops.py` counts repeats
on the aggregated edges, with no time ordering, because this slice carries no
transfer timestamps. The engine's `ordered_passes` rebuilds each trip round the
circle in time order inside a 24-hour window. So the one loop below is a loop by
the looser rule; whether it would survive the engine's rule is not tested here.
That is the next thing to fix, and it needs a slice with timestamps.

These are loops, not laundering, and nothing here has been scored. A slice of
1,001 blocks is a small window: a ring that spans a longer period will not appear
in it, and one that repeats more slowly than these blocks allow will not either.
Two of the engine's eight checks need transfer timestamps and account ages that
this slice does not carry, so the real loops are not scored at all rather than
scored on partial data.

## Reproducing it

```bash
pip install networkx
python fetch_transfers.py 99555572 99556572   # writes edges.json, floor per transfer
python find_loops.py                          # writes loops.json
python classify_loops.py                      # applies labels.py to loops.json
```

`edges.json` is not committed. Pass the block range above to reproduce this slice
exactly; with no arguments the fetch starts from the current tip and gives a
different slice.

## Labels

| Address | Public name | Kind | Source |
|---|---|---|---|
| `0x00000000…0000000000` | zero address | mint and burn | no contract code |
| `0x67366782…ab53e5cd6` | Uniswap V4: Pool Manager | router | PolygonScan name tag, 23 Dec 2026 |
| `0x3c482919…aac6fcd41c` | OKX Labs: DEX Router | router | PolygonScan name tag, 23 Dec 2026 |
| `0xfd78ee91…4ab58f5d002` | Circle CCTP: Token Minter V2 | bridge | PolygonScan name tag, 23 Dec 2026 |
| `0xdc5634cb…09ac6d78e2` | DTR: Treasury | treasury | PolygonScan name tag, 23 Dec 2026 |

Only addresses in `labels.py` are labelled. Everything else is unidentified, and
stays that way until someone can name a source for it.
