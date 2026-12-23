# Proposed upgrades, held off `main`

This branch holds work that is deliberately **not** on `main` and is **not
deployed**. The code here is real and it runs; this note says what has been run
and what has only been written.

## What is in the branch

| File | What it does |
|---|---|
| `radar/app/usdc.py` | Saves a block range of USDC transfers to `data/polygon_slice.json`. |
| `radar/app/loops.py` | Finds loops through one wallet, with a time budget, and says how much of the range it covered. |
| `radar/app/chainview.py` | `/api/chain`, `/api/deposit`, `/chain`: the loops in the saved slice, each with a reason. |
| `radar/app/triage.py` | Plain rules that say why a loop might not be laundering, and score chain loops for the console. |
| `radar/app/attest.py` | Venue outcomes signed against a dossier hash on Sepolia (EAS). |
| `radar/bench/amlworld.py` | Scores the loop rule against IBM's labelled AMLworld data. |
| `radar/bench/timing.py` | Times one deposit check as the transfer count grows. |
| `radar/data/labels.json` | Four PolygonScan name tags plus the zero address, so a reason can name a contract. |
| `radar/tests/test_upgrades.py` | Eight tests for the above. |

Two small changes to existing files: `main.py` mounts the chain router, and
`index.html` adds the footer link to `/chain`.

## The bot rule was tried and withdrawn

An earlier version of this branch sent a ring whose passes ran like a bot from
`freeze` to `escalate`. It was withdrawn, and the code is gone. Two reasons: it
overrode a published threshold while `/api/method` still advertised that
threshold, and it was evadable — a scripted launderer could run rapid passes
deliberately and dodge a freeze. A safety rule that can be dodged is worse than
no rule in a fraud demo. What a judge should see is a freeze threshold with
nothing quietly overriding it. `radar/tests/test_upgrades.py` asserts that the
engine has no such override.

## What has been run here

- `python -m pytest tests` from `radar/`: **25 passed** (17 in
  `tests/test_radar.py` and 8 in `tests/test_upgrades.py`).
- The demo bank still scores **RX-01 83, RX-02 77, RX-03 66**, with tiers
  `Freeze now`, `Freeze now`, `Escalate to fraud cell` — the same as `main`.
- `python bench/timing.py` runs. Its first row completes: 10,000 transfers,
  index built in 0.01 s, typical check 0.8 ms, slowest check 11 ms, planted loop
  found. **62 wallets were active at that size, not 200**, and the table now
  prints the number it checked. **The 100,000 row did not finish inside 100
  seconds** on this machine, so there is no number for it.

## What is only written, not run

- `app/usdc.py` has not fetched a live slice. `data/polygon_slice.json` is not in
  the repo, so `/chain` and `/api/deposit` return 404 until someone runs it
  against a Polygon RPC.
- `app/attest.py` has not written anything to Sepolia from here; no funded test
  wallet was used. The test for it checks the calldata selector only, and does
  not call `read_outcome`, so reading an outcome back is untested.
- `bench/amlworld.py` has no data in the repo. No accuracy figure exists until
  someone downloads the two files from the dataset's Kaggle page and runs it.

## Known gaps

An outside review on 24 December 2026 found these and none of them are fixed
here. None of it is on `main` either.

1. `attest.py` decodes an outcome but does not verify it: it checks the schema
   UID only, so a stranger's, revoked or wrong-ring attestation reads as valid.
   Signing is not governed by the supervisor code or the approved plan, and the
   chain ID is not asserted against the RPC, so a misconfiguration could spend
   real ETH.
2. `bench/amlworld.py` cannot produce an honest measurement as shipped: the
   per-account search does not scale to that dataset, the parameters differ from
   the deployed rule, a whole-period index is retrospective, and precision and
   recall are called accuracy.
3. `/api/deposit` is unauthenticated and does a bounded but real search per
   request, and the first `/api/chain` request runs a 20-second scan under a
   lock. That is a CPU-amplification surface on a public host.
4. `usdc.py` trusts the RPC: no check of log address, topic, block range, the
   `removed` flag or duplicates, and no chain-ID check. Duplicate logs would
   inflate pass counts.

## Why it stays off `main`

The nine answers prepared for the entry say these things will be built inside
the event's 24 hours. Code written before the event cannot sit on `main` without
making those answers false. The submission record is still empty, so the entry
has not been filed yet; it is Irshaad's to file. Until it is filed, nothing here
ships.

Two things to weigh before merging, whatever the timing:

1. A hub-skipped search is reported as incomplete, not clear: accounts with more
   than 50 partners are not walked through, and the console now says so.
2. `loops.py` gives up when its time budget runs out and reports the range it
   covered. A short answer is never reported as clear.

Do not merge `main` into this branch and do not deploy it.
