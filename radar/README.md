# Trace X — ring radar

Find the ring, not just the account.

The trail demo follows one reported payment forward. Trace X starts from the other end: it reads the whole bank, finds loops of accounts that keep passing money to each other, scores each loop, and turns that into a takedown plan with a signature on it.

Same problem space, different question. A trail tool answers "where did this payment go". Trace X answers "which circles repeat, and which should a person review first".

## What the console does

1. **Radar.** Every loop the engine finds in the window, ranked by how much it looks like a laundering ring. Each card carries the score, the tier, how many accounts are in the circle, how much moves per pass, and how many times the circle has run.
2. **Ring dossier.** The circle drawn as a loop with each hop and its amount, every member classified as the entry point, a relay, or a cash-out, and the proposed action for each.
3. **Score breakdown.** Eight written checks, each with its points, its threshold, and the number that fired or missed. Nothing is hidden behind a model.
4. **Takedown plan.** One plan per ring: the holds it asks for, the legal basis, who proposed it, and a supervisor's sign-off. Roles are a demo switch, not a login.
5. **Activity.** Every proposal and sign-off, with actor, ring and time.

## How a ring is found

The bank is a directed graph of transfers. Trace X keeps every transfer of ₹25,000 or more, then looks for simple cycles of three to nine accounts. A loop only counts as a ring if **every hop in it has run at least twice, in time order**: a path that happens to close once is ordinary business, a circle that repeats is a process.

That single rule is what keeps the radar quiet. On the synthetic bank it returns three rings out of roughly 2,600 transfers, and all three are the planted ones.

## How a ring is scored

Eight checks, each with fixed points. The score is the sum of what fired, out of 100.

| Points | Check |
| --- | --- |
| 20 | The circle closes inside a day |
| 18 | Members pass on almost everything they receive (85% or more) |
| 15 | Most members opened in the last four months (60% or more) |
| 12 | The same circle runs three times or more |
| 10 | Each hop is smaller than the one before, by up to 15% |
| 10 | More than ten lakh moved around the circle in one pass |
| 8 | Five or more accounts in the circle |
| 7 | Hops are round numbers |

Tiers: **70 and above Freeze now**, 50 to 69 Escalate to fraud cell, 30 to 49 Watch, below 30 no action.

Members are classified by where the money enters and leaves the circle. An account that receives most of its ring money from outside the ring is the **entry** (verify the holder). An account that sends most of it back outside is a **cash-out** (freeze request). Everything else is a **relay** (escalate to the fraud cell).

## Honest limits

- **Synthetic data.** 440 accounts and about 2,600 transfers, generated deterministically. No real bank, UPI or customer data.
- **No model.** The ring score is eight written checks. There is no machine learning here, and the console does not claim any.
- **It finds loops, not every kind of laundering.** A ring that never closes a circle, or that closes it across banks outside this dataset, will not appear.
- **State lives in memory.** A restart clears plans and activity. That is deliberate for a demo: one container, no database to migrate.
- **It recommends, it does not act.** A hold needs a legal basis and a second person's sign-off.

## Run it

```bash
pip install -r requirements.txt
python run.py
```

Open http://127.0.0.1:8000. The bank is built and analysed at startup, so there is nothing to seed.

API: `/api/rings`, `/api/rings/{id}`, `/api/rings/{id}/takedown`, `/api/rings/{id}/approve`, `/api/rings/{id}/reject`, `/api/rings/{id}/anchor`, `/api/rings/{id}/anchor/verify`, `/api/rings/{id}/dossier`, `/api/verify`, `/api/rescan`, `/api/audit`, `/api/method`, `/api/health`.

To write anchors, set `TRACEX_ANCHOR_KEY`, `TRACEX_SUPERVISOR_CODE` and `TRACEX_SIGNERS` on the host. Without them the console runs and checks anchors but writes nothing.

Tests: `pip install pytest httpx`, then `python -m pytest tests` from this folder.

## Upgrades: chain view, deposit check, venue outcomes

None of this is deployed. Read `UPGRADES.md` at the repo root before relying on any of it.

- `app/usdc.py` saves a block range of USDC transfers to `data/polygon_slice.json`. `/chain` shows the loops in it. It has never fetched a live slice, so `/chain` and `/api/deposit` return 404 until someone runs it against a Polygon RPC.
- `app/triage.py` gives each chain loop a reason and scores it for the console. It never says "Freeze now" about a chain loop.
- `app/loops.py` checks one depositing wallet. If time runs out, or if busy accounts are skipped, the answer is marked incomplete and the console says so. It is not an all-clear.
- `app/attest.py` lets test wallets sign outcomes against a dossier hash on Sepolia. It has never been run from a funded wallet, and its test checks the calldata selector only.
- `bench/timing.py` runs and prints what it measured. `bench/amlworld.py` has no data in the repo and cannot produce an honest figure as shipped.
- Known gaps, unfixed: attestation is decoded but not verified, signing is ungoverned, the chain ID is not asserted, the deposit endpoint is unauthenticated, and the USDC reader trusts the RPC. `UPGRADES.md` lists them.
