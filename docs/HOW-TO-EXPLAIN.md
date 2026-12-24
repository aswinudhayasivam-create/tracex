# How to Explain Trace X

> **This describes the trail app, an earlier and separate product in this repo.** It is not the
> ring radar entered for Defy27. For that, see the [top-level README](../README.md).

## The One-Sentence Version

Trace X traces a reported scam payment across bank accounts in seconds, scores every account on the trail, and recommends a proportional action so analysts freeze real mules without harming innocent customers.

## The Thirty-Second Version

When a customer reports a scam transfer, criminals split and move the money across several mule accounts within minutes. Trace X follows that payment forward for up to four hops inside a 48-hour window, scores each account using both transparent rules and a machine-learning model, and explains each score in plain English. Instead of freezing every account on the path, it grades responses from Monitor up to Hold, requires supervisor approval with a legal basis for holds, and flags coerced or unwitting holders for verification first.

## The Two-Minute Version

Fraud teams face a painful trade-off after a scam report: act slowly and the money is withdrawn at an ATM; freeze everything on the transaction graph and you lock up innocent shops, freelancers, and students who were tricked into forwarding funds.

Trace X solves this by combining three pieces in one screen:

1. **Tainted-money tracing:** Starting from the victim's transfer, it traces where the stolen funds actually went over 48 hours and four hops, ignoring unrelated background payments.
2. **Dual-engine scoring with plain explanations:** Every account on the trail is scored by a 9-rule baseline and an XGBoost model. Analysts see both scores side by side along with three plain-English sentences explaining what drove the score—such as forwarding 98% of incoming funds within seven minutes.
3. **Proportional governance:** Scores map to four graded actions: Monitor (under 40), Verify holder (40–59), Escalate to fraud cell (60–79), and Hold request (80+). Any Hold requires a written legal basis and a supervisor's approval. If an account matches the profile of a newly opened, low-value, single-handler account (`possibly unwitting`), the system downgrades a Hold recommendation to Verify holder so a human checks before freezing.

## Five Questions People Ask (and Honest Answers)

### 1. Is the data real?
No. Every account, transaction, and case in the demo is 100% synthetic. We built 431 Indian bank accounts and 3,108 transactions across a 30-day window—including two mule rings, a coerced student, a busy grocery store, a freelancer, and 400 background customers—so anyone can test the full workflow without touching customer PII.

### 2. How accurate is it?
On our synthetic holdout split by account, the model scores **ROC-AUC 0.60**, **PR-AUC 0.46**, **precision 0.67**, **recall 0.40**, and **F1 0.50**, with **precision@10 of 0.2** compared to **0.4 for the rule baseline**. Because the training labels are the bank's own synthetic mule flags, those numbers measure how well the model ranks accounts on a small demo dataset—not real-world fraud detection accuracy.

### 3. What if it flags an innocent person?
Two safeguards prevent automatic harm. First, high-risk accounts are never frozen automatically: an analyst must submit a written legal basis and a supervisor must approve the hold. Second, the fairness check detects accounts that look like unwitting holders (opened under 120 days ago, paid by at most three senders, average transfer under ₹20,000, forwarding over 80%) and automatically downgrades a Hold recommendation to **Verify holder**.

### 4. Why not just use rules?
Rules are transparent and catch clear patterns—on our synthetic data, the rule baseline actually beats the model on top-10 precision and catches cash-out businesses that hold balances. However, rules rely on hard cutoffs (such as holding funds for 30 minutes vs. 31 minutes), whereas a tree model combines continuous ratios across 19 features. Showing both scores side by side gives analysts the clarity of rules and the nuance of statistical ranking.

### 5. Why not just use a graph database?
A graph database stores nodes and edges, which is only the first step. Fraud investigators still need 48-hour sliding-window aggregations, proportional tainted-amount conservation, SHAP feature explanations, role-based supervisor approvals, and an immutable audit trail. NetworkX in Python handles a four-hop subgraph in milliseconds inside the same transactional database that stores cases, approvals, and audit logs.

## Words to Avoid (and What to Say Instead)

| Avoid Saying | Say Instead |
| :--- | :--- |
| "AI-powered autonomous freeze" | "Ranked decision support with mandatory supervisor sign-off for holds" |
| "SHAP values / feature attribution vector" | "Plain-English reasons showing what pushed the risk score up or down" |
| "99% accurate fraud detection" | "A synthetic demonstration comparing a gradient-boosted model against a 9-rule baseline" |
| "Graph neural network / deep learning" | "Four-hop breadth-first trail trace paired with tabular behavioral features" |
| "Blocked the criminal" | "Recommended a proportional action—Monitor, Verify, Escalate, or Hold—logged for audit" |
| "Real customer transactions" | "Synthetic Indian banking dataset built to test false positives and unwitting holders" |
