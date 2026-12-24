# Trace X — ring radar

**Live console: https://tracex-radar.onrender.com**

Trace X reads a transaction graph and finds loops: circles of
accounts that keep passing money around until it returns to where it started.
A loop only counts as a ring if every hop in it has run at least twice — a
path that closes once is ordinary business, a circle that repeats is a process.

Each ring is scored out of 100 by eight written checks, each with its points
and the number that fired or missed; nothing is hidden behind a model. A score
of 70 freezes only if a check about the accounts or the amounts also fired;
shape alone escalates. Harmless circles that use round amounts or new accounts
can still be flagged for a freeze. Every
account in the circle gets a role — entry, relay, or cash-out — and a proposed
action matched to that role. The console then builds a takedown plan for the
ring: the freezes it asks for, the legal basis, who proposed it, and a
supervisor's sign-off. Roles are a demo switch, not a login.

The ring radar lives in [`radar/`](radar/) (Python, FastAPI, NetworkX,
server-rendered console, no database; see [`radar/README.md`](radar/README.md)
for how rings are found and scored). Run it with:

```bash
cd radar
pip install -r requirements.txt
python run.py
```

## Chain work so far

**The console can anchor.** With a signing key and a supervisor code set on the
host, signing off a takedown plan hashes that ring's dossier and writes the hash
into a Sepolia testnet transaction. It also reads a transaction back and checks
the hash, the ring, the sending wallet and that the transaction succeeded. No
console-written transaction has been published yet. The key and the code are
supplied by the host and are never stored in this repo. See
[`radar/app/chain.py`](radar/app/chain.py).

**The first anchor was made by hand.** Before that code existed, on 23 December
2026, the SHA-256 of
[`docs/anchor/RX-01-dossier.json`](docs/anchor/RX-01-dossier.json) was written
into Sepolia transaction
`0xda9a3d5973fa04d8bc2decb4835ad6ff568d0c91bcc57ad33e20f2d717c9c8c8`, block
12397277, by the wallet that signed it. The console did not write that
transaction. It is kept as its own dated fact, not as evidence of the code above.

**Polygon read.** 1,001 blocks of native USDC, about 33 minutes of chain time:
15,221 Transfer logs. Applying the 285 USDC floor to each transfer, as the engine
does, leaves 1,157 transfers over 731 edges. From those there are 55 candidate
loops of 3 to 9 accounts, and **one** in which every hop repeated. It includes
`0xdc5634cb…`, which PolygonScan labels DTR: Treasury. The label does not explain
the loop, and the other two addresses are unidentified. Its transfers do run
forward in time, three times round, so the loop is real and still unexplained.

An earlier version of this run applied the floor to the total each pair moved
rather than to each transfer, which reported 20 repeated loops. That was wrong,
and this is the corrected result. These are loops, not proven laundering, and
they have not been scored. The scripts, the slice and the result are in
[`docs/polygon/`](docs/polygon/).

> **Also in this repo: the trail app.** An earlier and separate product that
> traces one reported scam payment forward. It is not the ring radar above. See
> [`docs/TRAIL-APP.md`](docs/TRAIL-APP.md).
