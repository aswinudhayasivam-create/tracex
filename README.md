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

> **Also in this repo: the trail app.** Everything below describes a separate,
> earlier product that shares this repository — a tool that traces one reported
> scam payment forward. It is not the ring radar above.

## The trail app

Trace a reported scam payment, score every account on the trail, and act in proportion.

When a customer reports a scam transfer, fraud analysts have minutes to trace where the money went before it leaves the bank. Most tools either dump a raw transaction table or freeze every account on the path, including innocent merchants and coerced students.

Trace X traces the reported payment forward across accounts inside a 48-hour window, computes behavioural and trail features for every account reached, and ranks them with both a transparent rule engine and a gradient-boosted model. Each account receives plain-English reasons for its score and a graded action matched to its risk level.

High-impact freezes require a written legal basis and a supervisor's sign-off, while accounts matching the profile of an unwitting holder are routed to verification before any hold is placed. Every view, proposal, approval, and pre-payment check is written to an immutable audit log.

## Three Questions It Answers

1. **Which account to act on first:** Ranks every account on the money trail by risk score and tainted rupee volume so analysts start at the bottleneck rather than reading rows chronologically.
2. **How strongly to act:** Maps each account to one of four proportional tiers—Monitor, Verify holder, Escalate to fraud cell, or Hold request—with a fairness check for possibly-unwitting holders.
3. **Why the score is high:** Explains each score in plain banker sentences derived from feature attributions, alongside both the model score and the rule baseline score.

## Run It

```bash
pip install -r requirements.txt
python run.py
```

Open http://127.0.0.1:8000 on port 8000. On first boot, run.py creates the SQLite database, seeds the synthetic dataset, trains the model, and starts the server.

To use PostgreSQL instead of SQLite, set TRACEGUARD_DATABASE_URL before starting.

## Demo Logins

All four accounts share the password Trace X#2026:

| Role | Email | Capabilities |
| --- | --- | --- |
| Analyst | analyst@traceguard.demo | Open cases, inspect trails, propose actions and holds |
| Supervisor | supervisor@traceguard.demo | Approve or reject hold requests, read audit log, run all analyst workflows |
| Viewer | viewer@traceguard.demo | Read cases, trails, model card, and audit log (read-only) |
| Admin | admin@traceguard.demo | Full operational and approval access across all views |
## What the Demo Shows

Open a reported scam case: Sign in as analyst@traceguard.demo and open MR-2026-0001 (Priya Raghavan, ₹1,85,000 reported).

Read the money trail: Inspect the left-to-right Cytoscape graph showing the victim transfer entering ACC-2001, splitting three ways, passing through five transit accounts, and reaching two cash-out accounts in four hops.

Compare engines and reasons: Click an account on the graph or ranked worklist to read its three plain-English reason sentences, tainted inflow/outflow numbers, model score, and rule baseline score side by side.

Propose and approve a hold: Request a hold on a high-risk mule with a written legal basis, then sign in as supervisor@traceguard.demo to approve it in the Approvals queue and verify the entry in the Audit log.

See the fairness guardrail: Open MR-2026-0003 (Rekha Devi) and select ACC-5001 (Arun Prakash) to see the possibly unwitting tag downgrade a hold recommendation to Verify holder.

## How It Works

Tracer (backend/app/core/tracer.py): Runs a breadth-first search up to four hops inside a 48-hour window from the incident timestamp, propagating tainted amounts proportionally and assigning victim, entry, transit, and cashout roles.

Feature Engine (backend/app/core/features.py): Computes 19 behavioural, timing, structural, and graph-context features per account using pandas with zero NaNs.

Two Scoring Engines (backend/app/core/risk.py): Evaluates every account with both a 9-rule transparent baseline (rule_score) and an XGBoost classifier (model_score) trained on account-level features.

Action Planner (backend/app/core/planner.py): Maps scores into four graded actions, applies the unwitting-holder fairness rule, and enforces supervisor approval on holds.

Explainer (backend/app/core/explain.py): Converts SHAP feature attributions (with automatic fallback to rule reasons) into short, jargon-free sentences.

Audit Log (backend/app/routers/api.py): Records every login, case creation, decision proposal, supervisor approval or rejection, and pre-payment check.

## Scores and Actions
| Score Range | Tier | Action | Governance Rule |
| Below 40 | monitor | Monitor | Recorded immediately; keep automated alerts active |
| 40 to 59 | verify | Verify holder | Recorded immediately; confirm source of funds with customer |
| 60 to 79 | escalate | Escalate to fraud cell | Recorded immediately; send trail packet to cyber fraud cell |
| 80 and above | hold | Hold request | Requires written legal basis and supervisor approval (downgraded to Verify holder if possibly unwitting) |
## Honest Limits

The data is synthetic: All 431 accounts, 3,108 transactions, and three cases are generated for demonstration; nothing in the repository comes from real bank records.

Accuracy figures describe a demonstration: On the holdout split by account, the XGBoost model achieves ROC-AUC 0.60, PR-AUC 0.46, precision 0.67, recall 0.40, and F1 0.50 (precision@10 of 0.2 against 0.4 for the rule baseline). These numbers reflect the small synthetic dataset, not production performance.

Training on the bank's own flags: The training labels are the synthetic bank mule flags, so the model partly learns the bank's existing flagging heuristics rather than ground-truth criminal convictions.

Rule baseline matches the model at the top: On this dataset the rule baseline matches or beats the model in top-10 precision, which is why both scores are displayed side by side on every account.

Per-account scoring misjudges cash-out businesses: A per-account model under-scores the two cash-out current accounts (ACC-4001 and ACC-4002) because they hold balances and resemble legitimate merchants; the rule engine and trail position catch them.

Four-hop trace boundary: The money-trail search stops at four hops and 48 hours by design so investigators focus on actionable near-term recovery rather than unbounded downstream noise.

## Project Layout
```
.
├── backend/
│   └── app/
│       ├── cli.py              # CLI commands: seed, train, reset, users
│       ├── config.py           # Environment settings, thresholds, tier definitions
│       ├── database.py         # SQLAlchemy 2.0 engine and session management
│       ├── main.py             # FastAPI app, lifespan startup, static SPA serving
│       ├── models.py           # ORM models (User, Account, Transaction, Case, ActionRequest, AuditLog, PrePaymentCheck)
│       ├── schemas.py          # Pydantic request and response contracts
│       ├── security.py         # PyJWT tokens, bcrypt password hashing, RBAC dependencies
│       ├── core/
│       │   ├── explain.py      # SHAP-to-plain-English explanation templates
│       │   ├── features.py     # 19-feature pandas behavioral extraction
│       │   ├── planner.py      # Graded action mapping, fairness rule, worklist ranking
│       │   ├── risk.py         # Rule baseline + XGBoost training and inference
│       │   ├── seed.py         # Deterministic synthetic dataset generator
│       │   └── tracer.py       # NetworkX breadth-first tainted-money tracer
│       └── routers/
│           └── api.py          # REST API endpoints under /api
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DATASET.md
│   ├── DEMO-SCRIPT.md
│   └── HOW-TO-EXPLAIN.md
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── tailwind.config.js
│   ├── vite.config.js
│   └── src/
│       ├── api.js              # Fetch wrapper with Bearer token handling
│       ├── App.jsx             # Auth shell, role-aware navigation, health notice
│       ├── index.css           # Dark theme utilities
│       ├── main.jsx
│       ├── pages.jsx           # Cases, Case detail, Approvals, Pre-Payment, Audit, Model Card
│       └── components/
│           ├── GraphView.jsx   # Cytoscape.js directed trail graph
│           ├── NodePanel.jsx   # Account risk breakdown, reasons, and action form
│           └── Worklist.jsx    # Priority-ranked account table
├── tests/
│   ├── conftest.py
│   ├── test_api.py
│   └── test_core.py
├── pytest.ini
└── run.py                      # Single-command demo launcher
```

## Tests

Run the test suite with:

```bash
python -m pytest
```


The suite currently runs 15 tests covering deterministic seeding, four-hop trail conservation, feature calculation, model and rule separation, fairness downgrades, plain-English explanations, role-based access control, hold approvals, pre-payment checks, and audit logging.

## Run it as a live demo

The app is one service: FastAPI serves the API, the built UI and the landing page on the same
port. There is no separate web server and no separate database server to run.

### Locally

```
pip install -r requirements.txt
python run.py                       # http://127.0.0.1:8000
```

`run.py` creates the database, seeds the synthetic dataset and trains the risk model on first
run, then prints the demo logins. Set `PORT` / `HOST` to bind somewhere else.

### On a host

The service is built to survive an ephemeral filesystem:

* **It seeds itself on boot.** The database, the 431 accounts, the 3,108 transfers and the
  planted ring are created on the first request if the data directory is empty. The generator is
  fixed-seed, so every restart rebuilds the identical dataset, including case MR-2026-0001.
* **It binds the port the host gives it** (`$PORT`) and serves everything from that one port:
  `/` is the landing page, `/app` is the working app, `/api/*` is the API.
* **Data lives in `TRACEGUARD_DATA_DIR`** (default `./data`, set to `/tmp/traceguard-data` in the
  Docker image) so it does not need a writable application directory.

Render, free instance, native Python runtime:

| Field | Value |
| --- | --- |
| Repository | the public Git URL of this project |
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python -m uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/api/health` |
| Instance Type | Free |
| Env vars | `TRACEGUARD_DATA_DIR=/tmp/traceguard-data`, `TRACEGUARD_JWT_SECRET=<any long random string>` |

A `Dockerfile` and a `render.yaml` are in the repository if the host prefers a container or a
blueprint. The image runs as a single uvicorn process on `$PORT`.

A free instance sleeps when nobody visits it. The first visit after a quiet spell waits for the
service to wake and then for the seed, which takes a couple of seconds.
