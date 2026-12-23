# The Polygon run

One read of real chain data, kept here so the numbers in the top-level README
can be checked rather than believed.

## What was read

- Chain: Polygon mainnet.
- Token: native USDC, `0x3c499c542cef5e3811e1192ce70d8cc03d5c3359`.
- Event: `Transfer(address,address,uint256)`.
- Blocks: 99555572 to 99556572, about 33 minutes of chain time. The fetch walks
  `fromBlock` to `toBlock` inclusive in 100-block chunks, so the slice is one
  block wider than the nominal 1,000. The tip when the run started was 99556572.
- 15,210 Transfer logs. Eight were self-transfers (`from == to`) and were
  dropped. The remaining 15,202 transfers collapse to 5,783 distinct
  address-to-address edges over 5,037 distinct addresses.

## What was found

At a floor of 285 USDC (about Rs 25,000 at the time), 829 edges remain:

- 93 candidate loops of 3 to 9 accounts.
- 20 loops in which every hop ran at least twice.
- 37 distinct addresses across those 20 loops: 23 carry contract code, 13 are
  plain accounts, and 1 is the zero address, where mints and burns are recorded.

`loops.json` lists all 20 loops with their length, their minimum repeat count
and how many members carry contract code, then all 37 addresses marked
`contract`, `eoa` or `zero_address`. **No other address is labelled with an
owner.** None has been identified yet; that is the next piece of work.

## What this does not show

These are loops, not laundering. Repeat counts of 11, 22 and 45 look more like
bots or exchange routing than like mule networks, and 23 addresses carry
contract code we have not identified, so some are probably swap routers or
pools. The engine finds circles that close and repeat. Telling a router from a
mule needs labelled data this run does not have.

## Reproducing it

```bash
pip install networkx
python fetch_transfers.py 99555572 99556572   # writes edges.json
python find_loops.py                          # writes loops.json
```

`edges.json` is about 620 KB and is not committed. Pass the block range above
to reproduce this slice exactly; with no arguments the fetch starts from the
current tip, which will give a different slice and different numbers.
