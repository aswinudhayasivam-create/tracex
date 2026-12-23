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
`contract`, `eoa` or `zero_address`.

## What the labels found

Five of the 37 addresses carry a public name tag, each read off that address's
own page on PolygonScan on 23 December 2026:

| Address | Public name | Kind |
|---|---|---|
| `0x67366782…ab53e5cd6` | Uniswap V4: Pool Manager | router |
| `0x3c482919…aac6fcd41c` | OKX Labs: DEX Router | router |
| `0xfd78ee91…4ab58f5d002` | Circle CCTP: Token Minter V2 | bridge |
| `0xdc5634cb…09ac6d78e2` | DTR: Treasury | treasury |
| `0x00000000…0000000000` | zero address | mint and burn |

Applying those labels marks **9 of the 20 loops as explained by routing**: each
one passes money through a labelled router, bridge, treasury or the mint-and-burn
address, so there is no ring of cooperating accounts to explain. **11 loops
survive with no labelled infrastructure in them at all.** Those are in
`loops.json` under `classification.no_labelled_infrastructure`, and they are the
only ones worth arguing about.

The other 32 addresses are unidentified. They are marked as such rather than
guessed: an address is not called a router here because it behaves like one.

## What this does not show

These are loops, not laundering. Repeat counts of 11, 22 and 45 look more like
bots or exchange routing than like mule networks, and 22 addresses carry
contract code that is still unidentified. Labelling removed the loops that were
only routing; it does not turn the 11 that remain into evidence of crime. What
it does is narrow the question from 20 loops to 11, and say why for the other
nine.

## Reproducing it

```bash
pip install networkx
python fetch_transfers.py 99555572 99556572   # writes edges.json
python find_loops.py                          # writes loops.json
python classify_loops.py                      # applies labels.py to loops.json
```

`edges.json` is about 620 KB and is not committed. Pass the block range above
to reproduce this slice exactly; with no arguments the fetch starts from the
current tip, which will give a different slice and different numbers.
