# Trace X — ring radar

**Live console: https://tracex-radar.onrender.com**

Trace X reads a bank's whole transaction graph and finds loops: circles of
accounts that keep passing money around until it returns to where it started.
A loop only counts as a ring if every hop in it has run at least twice — a
path that closes once is ordinary business, a circle that repeats is a process.

Each ring is scored out of 100 by eight written checks, each with its points
and the number that fired or missed; nothing is hidden behind a model. Every
account in the circle gets a role — entry, relay, or cash-out — and a proposed
action matched to that role. The console then builds a takedown plan for the
ring: the freezes it asks for, the legal basis, who proposed it, and a
supervisor's signature. The proposer cannot sign their own plan.

The ring radar lives in [`radar/`](radar/) (Python, FastAPI, NetworkX,
server-rendered console, no database; see [`radar/README.md`](radar/README.md)
for how rings are found and scored). Run it with:

```bash
cd radar
pip install -r requirements.txt
python run.py
```

## Chain work so far

**The console anchors.** When a supervisor signs off a takedown plan, the
console builds the dossier for that ring, hashes it, and writes the hash into a
Sepolia testnet transaction. It also reads any transaction back and reports
whether the copy you hold still hashes to what the chain carries — the Verify
button in the console, or `GET /api/rings/{id}/anchor/verify`. Reads use
JSON-RPC over the standard library; the signing key is supplied by the host at
runtime and is never stored in this repo. See [`radar/app/chain.py`](radar/app/chain.py).

**The first anchor was made by hand.** Before that code existed, on 23 December
2026, the SHA-256 of
[`docs/anchor/RX-01-dossier.json`](docs/anchor/RX-01-dossier.json) was written
into Sepolia transaction
`0xda9a3d5973fa04d8bc2decb4835ad6ff568d0c91bcc57ad33e20f2d717c9c8c8`, block
12397277, by the wallet that signed it. The console did not write that
transaction. It is kept as its own dated fact, not as evidence of the code above.

**Polygon read.** 1,000 blocks of native USDC, about 33 minutes of chain time:
15,210 transfers. At a 285 USDC floor that left 93 candidate loops, and 20 in
which every hop had repeated. These are loops, not proven laundering. Repeat
counts such as 11, 22 and 45 look more like bots or exchange routing, and 23 of
the 37 addresses carry contract code we have not identified. The script, the
slice and the result are in [`docs/polygon/`](docs/polygon/).

> **Also in this repo: the trail app.** An earlier and separate product that
> traces one reported scam payment forward. It is not the ring radar above. See
> [`docs/TRAIL-APP.md`](docs/TRAIL-APP.md).
