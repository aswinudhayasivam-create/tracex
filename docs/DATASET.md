# Synthetic Dataset Specification

> **This describes the trail app, an earlier and separate product in this repo.** It is not the
> ring radar entered for Defy27. For that, see the [top-level README](../README.md).

> **Warning:** Nothing in this dataset is real. All 431 accounts, 3,108 transactions, user credentials, and scam narratives are synthetically generated in `backend/app/core/seed.py` (`random.Random(20261208)`) over the window **2026-11-10 00:00 IST to 2026-12-09 23:59 IST**.

## Account Groups (431 Total)

| Group (`synthetic_group`) | Account IDs | Count | Description |
| :--- | :--- | :---: | :--- |
| **Ring 1 (`ring1`)** | `ACC-1001`, `ACC-2001`–`ACC-2004`, `ACC-3001`–`ACC-3005`, `ACC-4001`–`ACC-4002`, `ACC-9001` | 13 | Fast-split scam network: 1 victim (`Priya Raghavan`), 1 entry mule (`Suresh Kumar`), 3 split mules (`ACC-2002`–`ACC-2004`), 5 layer-2 mules (`ACC-3001`–`ACC-3005`), 2 cash-out businesses (`Cash Point Enterprises`, `Sri Murugan Traders`), and the `ACC-9001` ATM cash-out sink |
| **Ring 2 (`ring2`)** | `ACC-1002`, `ACC-2101`–`ACC-2104`, `ACC-4101` | 6 | Slow five-hop chain: victim `Mohan Raj` (`ACC-1002`) through `ACC-2101` → `ACC-2102` → `ACC-2103` (unflagged by bank) → `Brightline Services` (`ACC-2104`) → `Quickcash Traders` (`ACC-4101`) → ATM |
| **Unwitting (`unwitting`)** | `ACC-1003`, `ACC-5001`, `ACC-5002` | 3 | Victim `Rekha Devi` (`ACC-1003`), handler `Sathish V` (`ACC-5002`), and student `Arun Prakash` (`ACC-5001`, opened 40 days prior) who receives four small task payouts and forwards them to `ACC-3001` within 25 minutes |
| **Decoys (`decoy`)** | `ACC-6001`–`ACC-6005`, `ACC-8101`–`ACC-8103` | 8 | Legitimate high-activity look-alikes (`Sri Lakshmi Stores`, `Nandhini Freelance Design`, `Nandhini Savings`, `Bluewave Retail Pvt Ltd`, `Vinayagam Textiles`) plus 3 foreign client payers |
| **Population (`population`)** | `ACC-7000`–`ACC-7399`, `ACC-8001` | 401 | 400 background retail and merchant accounts plus payroll employer `TechCorp India Payroll` (`ACC-8001`) generating ~2,600 salary, rent, POS, ATM, and P2P transfers |

## Exact Ring 1 Transaction Timeline (2026-12-08 IST)

Incident `MR-2026-0001` starts at **2026-12-08 10:12 IST** when `ACC-1001` transfers ₹1,85,000 in two UPI payments to `ACC-2001`:

| # | Time (IST) | From | To | Amount (₹) | Channel | Role / Note |
| :---: | :---: | :--- | :--- | :---: | :---: | :--- |
| 1 | 10:12 | `ACC-1001` | `ACC-2001` | 95,000 | UPI | Victim transfer 1 |
| 2 | 10:19 | `ACC-1001` | `ACC-2001` | 90,000 | UPI | Victim transfer 2 |
| 3 | 10:26 | `ACC-2001` | `ACC-2002` | 78,000 | IMPS | Split leg 1 |
| 4 | 10:28 | `ACC-2001` | `ACC-2003` | 52,000 | IMPS | Split leg 2 (unflagged wallet) |
| 5 | 10:31 | `ACC-2001` | `ACC-2004` | 51,000 | UPI | Split leg 3 |
| 6 | 10:39 | `ACC-2002` | `ACC-3001` | 40,000 | UPI | Hop 3 transit |
| 7 | 10:42 | `ACC-2002` | `ACC-3002` | 36,000 | IMPS | Hop 3 transit |
| 8 | 10:47 | `ACC-2003` | `ACC-3003` | 50,000 | IMPS | Hop 3 transit |
| 9 | 10:52 | `ACC-2004` | `ACC-3004` | 25,000 | UPI | Hop 3 transit (unflagged) |
| 10 | 10:55 | `ACC-2004` | `ACC-3005` | 24,000 | UPI | Hop 3 transit |
| 11 | 11:14 | `ACC-3001` | `ACC-4001` | 39,000 | IMPS | Consolidation to Cash Point Enterprises |
| 12 | 11:18 | `ACC-3002` | `ACC-4001` | 35,000 | IMPS | Consolidation to Cash Point Enterprises |
| 13 | 11:26 | `ACC-3003` | `ACC-4002` | 48,000 | IMPS | Consolidation to Sri Murugan Traders |
| 14 | 11:33 | `ACC-3004` | `ACC-4002` | 24,000 | UPI | Consolidation to Sri Murugan Traders |
| 15 | 11:41 | `ACC-3005` | `ACC-4002` | 23,000 | UPI | Consolidation to Sri Murugan Traders |
| 16 | 11:52 | `ACC-3003` | `ACC-6001` | 4,500 | UPI | Innocent counter purchase at Sri Lakshmi Stores |
| 17 | 12:05 | `ACC-4002` | `ACC-6005` | 12,000 | IMPS | Innocent supplier settlement to Vinayagam Textiles |
| 18 | 12:09 | `ACC-4001` | `ACC-6004` | 6,200 | NEFT | Innocent stock payment to Bluewave Retail Pvt Ltd |
| 19 | 12:20 | `ACC-4001` | `ACC-9001` | 70,000 | ATM | Cash-out withdrawal (hop 5, outside 4-hop trace) |
| 20 | 12:35 | `ACC-4002` | `ACC-9001` | 90,000 | ATM | Cash-out withdrawal (hop 5, outside 4-hop trace) |

## Intentional False-Positive Flags and Missed Mules

To test whether scoring adds value over static bank flags, the synthetic dataset intentionally plants both false positives and false negatives in `Account.bank_mule_flag`:

- **Two false-positive bank flags:** `ACC-6004` (`Bluewave Retail Pvt Ltd`) and `ACC-6005` (`Vinayagam Textiles`) carry `bank_mule_flag = True` even though they are established current accounts (opened 2020 and 2017) with steady retail inflows and healthy balance retention.
- **Unflagged ring members:** `ACC-2003` (`Rahul Menon`), `ACC-3004` (`Sameer P`), and `ACC-2103` (`Prakash V`) carry `bank_mule_flag = False` despite participating directly in rapid scam pass-through chains.
- **Innocent downstream recipients:** `ACC-6001`, `ACC-6004`, and `ACC-6005` receive small legitimate payments from Ring 1 nodes inside the 48-hour window so the trail worklist demonstrates **Monitor** and **Verify holder** tiers alongside **Hold request**.

## Reseeding the Database

To wipe and deterministically regenerate all 431 accounts, 3,108 transactions, 4 demo users, and 3 cases:

```bash
python -m backend.app.cli seed --reset


To drop and recreate all tables from scratch and retrain the model:

Bash
python -m backend.app.cli reset
python -m backend.app.cli train
