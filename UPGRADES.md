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
| `radar/app/triage.py` | Plain rules that say why a loop should not be frozen on sight. |
| `radar/app/attest.py` | Venue outcomes signed against a dossier hash on Sepolia (EAS). |
| `radar/bench/amlworld.py` | Scores the loop rule against IBM's labelled AMLworld data. |
| `radar/bench/timing.py` | Times one deposit check as the transfer count grows. |
| `radar/data/labels.json` | The five sourced PolygonScan name tags, so a reason can name a contract. |
| `radar/tests/test_upgrades.py` | Eight tests for the above. |

Three small changes to existing files: `engine.py` sends a ring whose passes run
like a bot from `freeze` to `escalate` (the score is untouched); `main.py`
mounts the chain router; `index.html` adds the footer link to `/chain`.

## What has been run here

- `python -m pytest tests` from `radar/`: **25 passed** (17 in
  `tests/test_radar.py`, the repairs that are on `main`, and 8 in
  `tests/test_upgrades.py`).
- The demo bank still scores **RX-01 83, RX-02 77, RX-03 66**, and the tiers are
  unchanged (`Freeze now`, `Freeze now`, `Escalate to fraud cell`). The bot rule
  does not move any of the three, because none of them has six or more passes
  with a median gap of ten minutes or less.
- `python bench/timing.py` runs. Its first row completes: 10,000 transfers,
  index built in 0.01 s, typical check 0.8 ms, slowest of 200 checks 11 ms,
  planted loop found. **The 100,000 row did not finish inside 100 seconds** on
  this machine, so there is no number for it.

## What is only written, not run

- `app/usdc.py` has not fetched a live slice. `data/polygon_slice.json` is not in
  the repo, so `/chain` has nothing to show until someone runs it against a
  Polygon RPC.
- `app/attest.py` has not written anything to Sepolia from here; no funded test
  wallet was used. The test covers reading an outcome back, not a live
  attestation.
- `bench/amlworld.py` has no data in the repo. No accuracy figure exists until
  someone downloads the two files from the dataset's Kaggle page and runs it.

## Why it stays off `main`

The nine answers prepared for the entry say these things will be built inside
the event's 24 hours. Code written before the event cannot sit on `main` without
making those answers false. The submission record is still empty, so the entry
has not been filed yet; it is Irshaad's to file. Until it is filed, nothing here
ships.

Two things to weigh before merging, whatever the timing:

1. The bot rule can only move a ring **down** a tier, never up. A launderer can
   use a script too, and `triage.py` says so in its own docstring.
2. `loops.py` gives up when its time budget runs out and reports the range it
   covered. A short answer is never reported as clear.

Do not merge `main` into this branch and do not deploy it.
