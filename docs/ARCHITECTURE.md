# Architecture

> **This describes the trail app, an earlier and separate product in this repo.** It is not the
> ring radar entered for Defy27. For that, see the [top-level README](../README.md).

Trace X is a three-layer web application built with Python 3.10, FastAPI, SQLAlchemy 2.0, pandas, NetworkX, XGBoost, SHAP, PyJWT, bcrypt, and pytest on the backend, and React 18, Vite 5, Tailwind CSS 3, and Cytoscape.js on the frontend. SQLite backs the local demo; setting `TRACEGUARD_DATABASE_URL` switches persistence to PostgreSQL.

## Three Layers

1. **Presentation Layer (`frontend/`):** A single-page React 18 application bundled by Vite 5 and styled with Tailwind CSS 3. Cytoscape.js renders the directed money trail, while role-aware views expose Cases, Supervisor Approvals, Pre-Payment Check, Audit Log, and Model Card.
2. **API & Governance Layer (`backend/app/routers/api.py`, `security.py`, `schemas.py`):** FastAPI endpoints under `/api` validate inputs with Pydantic, enforce role-based access control via PyJWT bearer tokens, persist state through SQLAlchemy 2.0, and write every state transition to `AuditLog`.
3. **Decision & Graph Core (`backend/app/core/`):** Pure Python modules (`tracer`, `features`, `risk`, `explain`, `planner`) that trace transactions, compute account features, score risk with two independent engines, generate plain-English reasons, and enforce proportional action rules.

## Request Flow: Opening a Case

```text
Browser (React)
  │  GET /api/cases/{id}  (Authorization: Bearer <jwt>)
  ▼
FastAPI Router (backend/app/routers/api.py)
  ├─► security.current_user() ──► decode PyJWT & load User
  ├─► tracer.build_trail(db, case)
  │     └─► BFS up to 4 hops in [incident_at, incident_at + 48h]
  │         assigns roles (victim, entry, transit, cashout) & tainted amounts
  ├─► features.trail_features(db, trail)
  │     └─► 19 pandas features per account as of window_end
  ├─► risk.score_account() & risk.rule_score()
  │     └─► XGBoost probability (0-100) + 9-rule baseline score (0-100)
  ├─► explain.explain_account()
  │     └─► SHAP TreeExplainer top 3 drivers -> plain banker sentences
  ├─► planner.plan_account() & planner.rank_nodes()
  │     └─► tier_for(score), fairness_tag check, priority sort
  └─► merge latest ActionRequest per account ──► JSON CaseDetail

Trace Algorithm (backend/app/core/tracer.py)

build_trail constructs a directed subgraph around a single reported scam incident:

Time Window: [case.incident_at, case.incident_at + 48 hours]. Transactions outside this window are ignored.

Root and First Hop: The victim (hop = 0) is connected only via outgoing transfers to case.first_receiver_id (hop = 1) inside the window. Those transfers establish total_tainted.

Breadth-First Expansion: From the first receiver, BFS expands outgoing transactions up to TRACE_DEPTH = 4 hops. When an edge reaches a newly discovered account at parent_hop + 1 <= 4, the node is added. If an edge connects two accounts already in the graph, the edge is retained so internal loops remain visible.

Proportional Tainted Attribution: Nodes are processed in hop order. A node's tainted_in is the sum of arriving tainted amounts (capped at its actual window in_amount). Its tainted_out = min(tainted_in, out_amount) is distributed across outgoing edges in timestamp order proportional to each transfer's rupee amount, rounded to two decimals.

Trail Roles:

victim: hop == 0

entry: hop == 1

cashout: no outgoing transactions inside the 48-hour window and receives at least one transfer from hop >= 2

transit: all other intermediate accounts on the trail

Feature Engine (backend/app/core/features.py)

account_features computes 19 features over [as_of - window_hours, as_of] (default 48 hours), replacing any missing or non-finite values with 0.0:

Group	Features	What They Capture
Flow	in_count, out_count, in_amount, out_amount, avg_amount, max_amount, pass_through_ratio, retention_ratio	Volume, transaction counts, and how much incoming money leaves (min(1, out_amount / in_amount)) versus stays
Structure	unique_senders, unique_receivers, fan_out_ratio, round_amount_share, structuring_share	Fan-in/fan-out dispersion, exact multiples of ₹5,000, and transfers clustered between ₹45,000 and ₹49,999
Timing	median_hold_minutes, burst_score, night_share, account_age_days, dormancy_days	Minutes from inbound credit to next outbound transfer, peak transfers in any 10-minute window, 00:00–05:00 share, account age, and prior inactivity gap
Graph Context	terminal_share	Share of outbound rupee volume sent to receivers that have zero outbound transactions in the same window
Why the Model Is Shallow and Regularised

risk.train_model fits an XGBClassifier with n_estimators=250, max_depth=3, learning_rate=0.08, subsample=0.9, colsample_bytree=0.8, and scale_pos_weight = negatives / positives.

With 431 total accounts and fewer than two dozen positive mule flags in the synthetic dataset, deep trees memorize individual account IDs or exact rupee amounts. Limiting tree depth to 3 and subsampling both rows (0.9) and columns (0.8) forces the classifier to rely on generalizable combinations—such as high pass_through_ratio paired with low median_hold_minutes and young account_age_days—while scale_pos_weight prevents the majority class from dominating the loss.

How Explanations Are Produced

explain.explain_account runs shap.TreeExplainer on the cached XGBoost model for the target account's feature vector, ranks features by absolute SHAP contribution, and maps the top three into REASON_TEXT templates (using {value} and {value_pct} placeholders). Positive SHAP values select the "up" sentence; negative SHAP values select the "down" sentence. If SHAP raises any exception, explain_account falls back automatically to explain_with_rules, ensuring analysts always receive readable sentences without raw underscored feature keys.

Role Matrix
Capability	Viewer	Analyst	Supervisor	Admin
Sign in & view own profile (/api/auth/me)	Yes	Yes	Yes	Yes
List and inspect cases & trails (/api/cases, /api/cases/{id})	Yes	Yes	Yes	Yes
Create a new scam trace case (POST /api/cases)	No (403)	Yes	Yes	Yes
Propose Monitor, Verify, Escalate, or Hold (POST /api/cases/{id}/decisions)	No (403)	Yes	Yes	Yes
View pending hold approvals (GET /api/approvals)	No (403)	No (403)	Yes	Yes
Approve or reject hold requests (POST /api/approvals/{id}/approve, /reject)	No (403)	No (403)	Yes	Yes
Run pre-payment mule check (POST /api/prepayment/check)	Yes	Yes	Yes	Yes
Read immutable audit log (GET /api/audit)	Yes	No (403)	Yes	Yes
View model card & engine comparison (/api/model-card, /api/engines)	Yes	Yes	Yes	Yes
