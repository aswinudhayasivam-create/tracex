# Five-Minute Demo Script

> **This describes the trail app, an earlier and separate product in this repo.** It is not the
> ring radar entered for Defy27. For that, see the [top-level README](../README.md).

Start the server with `python run.py` and open `http://127.0.0.1:8000` before beginning.

## Step 1: Sign In as the Analyst (0:00 – 0:30)

- **Click:** On the login screen, enter `analyst@traceguard.demo` and `TraceGuard#2026`, then click **Sign in**.
- **Say:** "We are signing in as Meera, a fraud analyst. Notice the footer banner reminding us that all 431 accounts and 3,108 transactions in this environment are synthetic."
- **What can go wrong:** If the login fails with `401`, check that `python run.py` finished seeding or run `python -m backend.app.cli seed --reset`.

## Step 2: Open Case MR-2026-0001 and Read the Graph (0:30 – 1:30)

- **Click:** On the **Cases** page, click the card for **`MR-2026-0001`** (Priya Raghavan, `₹1,85,000`).
- **Say:** "Priya reported two scam UPI transfers totaling ₹1,85,000. Reading the graph left to right, the money lands in Suresh Kumar's account, splits three ways across hop two, moves through five transit accounts at hop three, and reaches two cash-out current accounts at hop four—while leaving out hundreds of unrelated shop payments."
- **What can go wrong:** If the graph looks cramped on a narrow window, scroll or drag inside the graph canvas to zoom and pan.

## Step 3: Inspect the Entry Account and Compare Engines (1:30 – 2:30)

- **Click:** Click **`ACC-2001` (Suresh Kumar)** in the graph or row `#1` in the **Ranked Worklist** on the right.
- **Say:** "The detail panel shows why Suresh sits at the top: nearly all incoming money left within minutes across multiple receivers. Below the plain-English reasons, we show both the model score and the rule baseline score side by side so the analyst never has to trust a black box."
- **What can go wrong:** If another node is selected, click `Suresh Kumar (ACC-2001)` directly in the worklist table.

## Step 4: Request a Hold with a Legal Basis (2:30 – 3:15)

- **Click:** Click **Hold request**, enter `CrPC Sec 102 / NCRP Complaint 2026-8841` in **Legal basis**, add a short analyst note, and click **Send for supervisor approval**.
- **Say:** "Because freezing an account affects a customer's livelihood, an analyst cannot freeze it unilaterally. Submitting a hold requires a written legal basis and routes the decision to a supervisor."
- **What can go wrong:** Leaving the legal basis blank triggers a validation error (`A hold needs the legal basis recorded`); fill in the statutory or complaint reference and resubmit.

## Step 5: Switch to Supervisor, Approve, and Check Audit Log (3:15 – 4:15)

- **Click:** Click **Sign out** in the top bar, sign in as `supervisor@traceguard.demo` (`TraceGuard#2026`), open **Approvals** in the left navigation, click **Approve** on `MR-2026-0001` (`ACC-2001`), enter a note, and click **Confirm approval**. Then click **Audit log**.
- **Say:** "Ravi, the supervisor, reviews the legal basis and approves the hold. In the audit log, every action—login, case trace, hold proposal, and supervisor approval—is recorded with timestamp, actor, and role."
- **What can go wrong:** Analysts cannot see the **Approvals** or **Audit log** tabs (the API returns `403`); ensure you signed out of the analyst session first.

## Step 6: Show the Fairness Guardrail on MR-2026-0003 (4:15 – 5:00)

- **Click:** Click **Cases**, open **`MR-2026-0003`** (Rekha Devi, `₹30,000`), and select **`ACC-5001` (Arun Prakash)** in the worklist.
- **Say:** "Finally, in this task-scam case, student account Arun Prakash forwarded money within 25 minutes—which would normally trigger a hold. Because he was opened recently, received funds from only two senders, and moves small amounts, the fairness check tags him as `possibly unwitting` and downgrades the recommended action to **Verify holder** before any freeze."
- **What can go wrong:** If `MR-2026-0003` is missing from an older database file, run `python -m backend.app.cli reset` and restart `python run.py`.

## Step 6: Show the false positive (4:30 - 5:00)

Click **Sri Lakshmi Stores** on the graph. It is a real shop that took one small payment from the ring, so the rules score it 50 and would have the analyst verify the holder. The model scores it 0. A blue panel says **likely false positive** and explains that the rules would act harder while the analyst keeps it at monitor. Say the line out loud: "this is the account a blunt tool freezes, and this is why we show both engines."

Then open the Pre-Payment Check, run ACC-2001 for the red nudge and ACC-6001 for the green one, and close on that contrast.

## If someone asks the hard questions

- **Is the data real?** No. 431 accounts and 3,108 transactions, generated. Every number is a demonstration.
- **Does the model beat the rules?** Not on this data. The rule baseline scored precision@10 of 0.4 against the model's 0.2, which is exactly why both scores are on screen and why the product does not claim a winner.
- **What if it flags an innocent person?** That is the blue panel. The rules fire, the model clears, the analyst sees both, and nothing heavy happens without a written legal basis and a supervisor.
