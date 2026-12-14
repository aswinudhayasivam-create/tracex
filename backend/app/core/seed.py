from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select

from backend.app import models
from backend.app.database import session_scope
from backend.app.security import hash_password

DEFAULT_PASSWORD = "TraceGuard#2026"

IST = timezone(timedelta(hours=5, minutes=30))

DEMO_USERS: list[dict[str, str]] = [
    {
        "email": "analyst@traceguard.demo",
        "name": "Meera Analyst",
        "role": "analyst",
    },
    {
        "email": "supervisor@traceguard.demo",
        "name": "Ravi Supervisor",
        "role": "supervisor",
    },
    {
        "email": "viewer@traceguard.demo",
        "name": "Nithya Viewer",
        "role": "viewer",
    },
    {
        "email": "admin@traceguard.demo",
        "name": "Admin",
        "role": "admin",
    },
]

WINDOW_START = datetime(2026, 11, 10, 0, 0, tzinfo=IST)
WINDOW_END = datetime(2026, 12, 9, 23, 59, tzinfo=IST)

RING1_INCIDENT = datetime(2026, 12, 8, 10, 12, tzinfo=IST)
RING2_INCIDENT = datetime(2026, 11, 27, 15, 40, tzinfo=IST)

BANKS = ["HDFC", "ICICI", "SBI", "Axis", "Kotak", "Federal"]

FIRST_NAMES = [
    "Aarav", "Aditi", "Ajay", "Akash", "Anand", "Ananya", "Anitha", "Arjun",
    "Arvind", "Ashwin", "Balaji", "Bhavana", "Chandra", "Deepak", "Devi",
    "Dinesh", "Divya", "Ganesh", "Gayathri", "Gokul", "Harish", "Hemalatha",
    "Indira", "Jagadish", "Janani", "Jayakumar", "Kalyani", "Karthikeyan",
    "Kavitha", "Keerthi", "Kiran", "Krishna", "Lakshmi", "Madhan", "Mahesh",
    "Malathi", "Manikandan", "Manoj", "Meenakshi", "Mohan", "Murali", "Nandini",
    "Naresh", "Naveen", "Nithya", "Padma", "Pallavi", "Prabhu", "Pradeep",
    "Prakash", "Prasanna", "Preethi", "Priya", "Raghu", "Rahul", "Rajesh",
    "Ramesh", "Ramya", "Ranjith", "Revathi", "Rohini", "Sandeep", "Sandhya",
    "Sanjay", "Santhosh", "Saranya", "Saravanan", "Sathish", "Selvam",
    "Senthil", "Shankar", "Shanthi", "Shruti", "Siddharth", "Sindhu", "Siva",
    "Sneha", "Sowmya", "Sridhar", "Subhash", "Sudha", "Sujatha", "Suman",
    "Sundar", "Sunitha", "Suresh", "Swathi", "Tamil", "Uma", "Vasanth",
    "Venkatesh", "Vidya", "Vijay", "Vignesh", "Vinoth", "Vishnu", "Yamuna",
]

LAST_NAMES = [
    "Subramanian", "Krishnan", "Nair", "Menon", "Iyer", "Iyengar", "Rajan",
    "Pillai", "Reddy", "Rao", "Sharma", "Verma", "Patel", "Desai", "Kulkarni",
    "Joshi", "Bhat", "Shetty", "Hegde", "Chatterjee", "Banerjee", "Mukherjee",
    "Das", "Bose", "Sen", "Natarajan", "Sundaram", "Venkataraman", "Murugan",
    "Velmurugan", "Palanisamy", "Gounder", "Chettiar", "Mudaliar", "Naidu",
    "Varma", "Kaur", "Singh", "Malhotra", "Kapoor", "Mehta", "Shah",
    "Choudhury", "Mishra", "Tiwari", "Pandey", "Dubey", "Saxena", "Agarwal",
    "Bansal", "Gupta", "Jain", "Khanna", "Sethi", "Bajaj", "Rastogi",
    "Raghavan", "Balasubramanian", "Chandrasekhar", "Parthasarathy",
]

MERCHANT_NAMES = [
    "Sri Balaji Supermart", "Nilgiris Fresh Store", "A2B Adyar Bhavan",
    "Saravana Stores", "Murugan Idli Shop", "Apollo Pharmacy",
    "MedPlus Health", "Kovai Pazhamudir Nilayam", "Reliance Smart Point",
    "More Supermarket", "Kannan Departmental", "Pothys Retail",
    "Chennai Silks", "Sangeetha Veg Restaurant", "Anjappar Chettinad",
    "Shell Fuel Station", "IndianOil Express", "HPCL Auto Care",
    "Green Trends Salon", "Naturals Studio", "Poorvika Mobiles",
    "Croma Electronics", "Vasanth & Co", "Viveks Home Appliances",
    "Ratna Cafe", "Grand Sweets & Snacks", "Hot Breads Bakery",
    "Chai Kings", "Filter Coffee House", "Metro Water & Provisions",
]


def _naive_ist(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        dt = dt.astimezone(IST)
    return dt.replace(tzinfo=None)


def _filter_model_kwargs(model_cls: Any, data: dict[str, Any]) -> dict[str, Any]:
    cols = set(model_cls.__table__.columns.keys())
    return {k: v for k, v in data.items() if k in cols}


def _make_account(
    *,
    account_id: str,
    holder_name: str,
    bank_name: str,
    account_type: str,
    opened_at: datetime,
    synthetic_group: str,
    bank_mule_flag: bool = False,
    is_victim: bool = False,
    ifsc: str | None = None,
    balance: float = 25000.0,
) -> Any:
    bank_codes = {
        "HDFC": "HDFC0001204",
        "ICICI": "ICIC0000419",
        "SBI": "SBIN0003312",
        "Axis": "UTIB0000815",
        "Kotak": "KKBK0000462",
        "Federal": "FDRL0001408",
    }
    raw = {
        "id": account_id,
        "account_id": account_id,
        "holder_name": holder_name,
        "name": holder_name,
        "owner_name": holder_name,
        "bank_name": bank_name,
        "bank": bank_name,
        "ifsc": ifsc or bank_codes.get(bank_name, "HDFC0001001"),
        "ifsc_code": ifsc or bank_codes.get(bank_name, "HDFC0001001"),
        "account_type": account_type,
        "type": account_type,
        "opened_at": _naive_ist(opened_at),
        "created_at": _naive_ist(opened_at),
        "bank_mule_flag": bank_mule_flag,
        "mule_flag": bank_mule_flag,
        "is_mule_flagged": bank_mule_flag,
        "is_victim": is_victim,
        "victim_flag": is_victim,
        "synthetic_group": synthetic_group,
        "group": synthetic_group,
        "balance": round(balance, 2),
        "current_balance": round(balance, 2),
        "status": "active",
    }
    return models.Account(**_filter_model_kwargs(models.Account, raw))


def _make_tx(
    *,
    tx_id: str,
    from_acc: str,
    to_acc: str,
    amount: float,
    channel: str,
    timestamp: datetime,
    narration: str = "",
    reference: str | None = None,
) -> Any:
    ts = _naive_ist(timestamp)
    raw = {
        "ts": ts,
        "tx_id": tx_id,
        "transaction_id": tx_id,
        "from_account_id": from_acc,
        "source_account_id": from_acc,
        "sender_id": from_acc,
        "to_account_id": to_acc,
        "target_account_id": to_acc,
        "receiver_id": to_acc,
        "amount": round(float(amount), 2),
        "currency": "INR",
        "channel": channel,
        "mode": channel,
        "timestamp": ts,
        "occurred_at": ts,
        "created_at": ts,
        "narration": narration,
        "description": narration,
        "remarks": narration,
        "reference": reference or f"UTR{tx_id.replace('TX-', '')}",
        "utr": reference or f"UTR{tx_id.replace('TX-', '')}",
        "status": "completed",
    }
    return models.Transaction(**_filter_model_kwargs(models.Transaction, raw))


def _build_accounts(rng: random.Random) -> list[Any]:
    accounts: list[Any] = []

    def add(
        acc_id: str,
        name: str,
        acc_type: str,
        opened: datetime,
        group: str,
        flag: bool = False,
        victim: bool = False,
        bank: str | None = None,
        balance: float | None = None,
    ) -> None:
        accounts.append(
            _make_account(
                account_id=acc_id,
                holder_name=name,
                bank_name=bank or rng.choice(BANKS),
                account_type=acc_type,
                opened_at=opened,
                synthetic_group=group,
                bank_mule_flag=flag,
                is_victim=victim,
                balance=balance if balance is not None else rng.uniform(5000, 180000),
            )
        )

    # Ring 1: fast split
    add(
        "ACC-1001",
        "Priya Raghavan",
        "savings",
        datetime(2023, 6, 14, 11, 0, tzinfo=IST),
        "ring1",
        flag=False,
        victim=True,
        bank="HDFC",
        balance=42500.0,
    )
    add(
        "ACC-2001",
        "Suresh Kumar",
        "savings",
        RING1_INCIDENT - timedelta(days=41),
        "ring1",
        flag=True,
        bank="ICICI",
        balance=8400.0,
    )
    add(
        "ACC-2002",
        "Divya Sundaram",
        "savings",
        RING1_INCIDENT - timedelta(days=26),
        "ring1",
        flag=True,
        bank="Axis",
        balance=3150.0,
    )
    add(
        "ACC-2003",
        "Rahul Menon",
        "wallet",
        RING1_INCIDENT - timedelta(days=88),
        "ring1",
        flag=False,
        bank="Kotak",
        balance=2900.0,
    )
    add(
        "ACC-2004",
        "Fathima Azeez",
        "savings",
        RING1_INCIDENT - timedelta(days=19),
        "ring1",
        flag=True,
        bank="Federal",
        balance=2400.0,
    )

    ring1_layer2 = [
        ("ACC-3001", "Karthik R", 18, True, "SBI"),
        ("ACC-3002", "Vinoth K", 29, True, "HDFC"),
        ("ACC-3003", "Anjali M", 44, True, "ICICI"),
        ("ACC-3004", "Sameer P", 63, False, "Axis"),
        ("ACC-3005", "Deepa L", 22, True, "Kotak"),
    ]
    for acc_id, name, days_before, flag, bank in ring1_layer2:
        add(
            acc_id,
            name,
            "savings",
            RING1_INCIDENT - timedelta(days=days_before),
            "ring1",
            flag=flag,
            bank=bank,
            balance=rng.uniform(1200, 4800),
        )

    add(
        "ACC-4001",
        "Cash Point Enterprises",
        "current",
        RING1_INCIDENT - timedelta(days=210),
        "ring1",
        flag=True,
        bank="ICICI",
        balance=14200.0,
    )
    add(
        "ACC-4002",
        "Sri Murugan Traders",
        "current",
        RING1_INCIDENT - timedelta(days=140),
        "ring1",
        flag=True,
        bank="SBI",
        balance=11800.0,
    )
    add(
        "ACC-9001",
        "ATM withdrawals",
        "wallet",
        datetime(2024, 3, 18, 10, 30, tzinfo=IST),
        "ring1",
        flag=False,
        bank="SBI",
        balance=0.0,
    )

    # Ring 2: slow chain
    add(
        "ACC-1002",
        "Mohan Raj",
        "savings",
        datetime(2024, 2, 11, 14, 15, tzinfo=IST),
        "ring2",
        flag=False,
        victim=True,
        bank="SBI",
        balance=38200.0,
    )
    ring2_chain = [
        ("ACC-2101", "Ganesh Iyer", "savings", 38, True, "HDFC"),
        ("ACC-2102", "Lakshmi N", "savings", 54, True, "Axis"),
        ("ACC-2103", "Prakash V", "savings", 112, False, "Federal"),
        ("ACC-2104", "Brightline Services", "current", 76, True, "ICICI"),
    ]
    for acc_id, name, acc_type, days_before, flag, bank in ring2_chain:
        add(
            acc_id,
            name,
            acc_type,
            RING2_INCIDENT - timedelta(days=days_before),
            "ring2",
            flag=flag,
            bank=bank,
            balance=rng.uniform(1800, 6500),
        )
    add(
        "ACC-4101",
        "Quickcash Traders",
        "current",
        RING2_INCIDENT - timedelta(days=95),
        "ring2",
        flag=True,
        bank="Kotak",
        balance=9400.0,
    )

    # Unwitting student mule + handler + Case 3 victim
    add(
        "ACC-1003",
        "Rekha Devi",
        "savings",
        datetime(2021, 9, 8, 10, 30, tzinfo=IST),
        "unwitting",
        flag=False,
        victim=True,
        bank="HDFC",
        balance=54000.0,
    )
    add(
        "ACC-5001",
        "Arun Prakash",
        "savings",
        RING1_INCIDENT - timedelta(days=40),
        "unwitting",
        flag=True,
        bank="SBI",
        balance=4150.0,
    )
    add(
        "ACC-5002",
        "Sathish V",
        "savings",
        RING1_INCIDENT - timedelta(days=300),
        "unwitting",
        flag=True,
        bank="HDFC",
        balance=67500.0,
    )

    # Legitimate look-alikes (decoys)
    add(
        "ACC-6001",
        "Sri Lakshmi Stores",
        "current",
        datetime(2019, 8, 22, 10, 0, tzinfo=IST),
        "decoy",
        flag=False,
        bank="SBI",
        balance=412000.0,
    )
    add(
        "ACC-6002",
        "Nandhini Freelance Design",
        "savings",
        datetime(2021, 4, 9, 12, 30, tzinfo=IST),
        "decoy",
        flag=False,
        bank="HDFC",
        balance=148000.0,
    )
    add(
        "ACC-6003",
        "Nandhini Savings",
        "savings",
        datetime(2018, 11, 3, 9, 45, tzinfo=IST),
        "decoy",
        flag=False,
        bank="ICICI",
        balance=685000.0,
    )
    add(
        "ACC-6004",
        "Bluewave Retail Pvt Ltd",
        "current",
        datetime(2020, 7, 19, 15, 0, tzinfo=IST),
        "decoy",
        flag=True,
        bank="Axis",
        balance=890000.0,
    )
    add(
        "ACC-6005",
        "Vinayagam Textiles",
        "current",
        datetime(2017, 5, 12, 11, 20, tzinfo=IST),
        "decoy",
        flag=True,
        bank="Federal",
        balance=1240000.0,
    )

    # Employer & external settlement nodes for population / foreign clients
    add(
        "ACC-8001",
        "TechCorp India Payroll",
        "current",
        datetime(2016, 1, 10, 9, 0, tzinfo=IST),
        "population",
        flag=False,
        bank="HDFC",
        balance=9500000.0,
    )
    foreign_clients = [
        ("ACC-8101", "Northstar Digital Ltd UK", "ICICI"),
        ("ACC-8102", "Kestrel Studio GmbH", "HDFC"),
        ("ACC-8103", "Pacific Creative Inc", "Axis"),
    ]
    for acc_id, name, bank in foreign_clients:
        add(
            acc_id,
            name,
            "current",
            datetime(2019, 3, 1, 10, 0, tzinfo=IST),
            "decoy",
            flag=False,
            bank=bank,
            balance=2500000.0,
        )

    # Population: ACC-7000 to ACC-7399 (400 accounts)
    acc_types = ["savings", "savings", "savings", "current", "wallet"]
    base_2015 = datetime(2015, 1, 15, 10, 0, tzinfo=IST)
    span_days = (datetime(2026, 10, 30, 10, 0, tzinfo=IST) - base_2015).days
    for idx in range(400):
        acc_id = f"ACC-{7000 + idx}"
        if idx < len(MERCHANT_NAMES) and idx % 9 == 0:
            holder = MERCHANT_NAMES[idx % len(MERCHANT_NAMES)]
            a_type = "current"
        else:
            holder = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            a_type = rng.choice(acc_types)
        opened = base_2015 + timedelta(days=rng.randint(0, span_days))
        add(
            acc_id,
            holder,
            a_type,
            opened,
            "population",
            flag=False,
            bank=rng.choice(BANKS),
            balance=rng.uniform(2500, 320000),
        )

    return accounts


def _build_transactions(rng: random.Random) -> list[Any]:
    txs: list[Any] = []
    seq = 1

    def emit(
        from_acc: str,
        to_acc: str,
        amount: float,
        channel: str,
        ts: datetime,
        narration: str,
    ) -> None:
        nonlocal seq
        txs.append(
            _make_tx(
                tx_id=f"TX-{seq:06d}",
                from_acc=from_acc,
                to_acc=to_acc,
                amount=amount,
                channel=channel,
                timestamp=ts,
                narration=narration,
            )
        )
        seq += 1

    # 1. RING 1 EXACT TIMELINE (2026-12-08)
    d1 = datetime(2026, 12, 8, 0, 0, tzinfo=IST)
    ring1_events = [
        (10, 12, "ACC-1001", "ACC-2001", 95000.0, "UPI", "UPI/P2P/Investment deposit"),
        (10, 19, "ACC-1001", "ACC-2001", 90000.0, "UPI", "UPI/P2P/Investment topup"),
        (10, 26, "ACC-2001", "ACC-2002", 78000.0, "IMPS", "IMPS/Transfer/Ref 8821"),
        (10, 28, "ACC-2001", "ACC-2003", 52000.0, "IMPS", "IMPS/Transfer/Ref 8824"),
        (10, 31, "ACC-2001", "ACC-2004", 51000.0, "UPI", "UPI/P2P/Transfer"),
        (10, 39, "ACC-2002", "ACC-3001", 40000.0, "UPI", "UPI/P2P/Settlement"),
        (10, 42, "ACC-2002", "ACC-3002", 36000.0, "IMPS", "IMPS/Transfer/Ref 8840"),
        (10, 47, "ACC-2003", "ACC-3003", 50000.0, "IMPS", "IMPS/Wallet payout"),
        (10, 52, "ACC-2004", "ACC-3004", 25000.0, "UPI", "UPI/P2P/Transfer"),
        (10, 55, "ACC-2004", "ACC-3005", 24000.0, "UPI", "UPI/P2P/Transfer"),
        (11, 14, "ACC-3001", "ACC-4001", 39000.0, "IMPS", "IMPS/Vendor payment"),
        (11, 18, "ACC-3002", "ACC-4001", 35000.0, "IMPS", "IMPS/Vendor payment"),
        (11, 26, "ACC-3003", "ACC-4002", 48000.0, "IMPS", "IMPS/Trade settlement"),
        (11, 33, "ACC-3004", "ACC-4002", 24000.0, "UPI", "UPI/Merchant pay"),
        (11, 41, "ACC-3005", "ACC-4002", 23000.0, "UPI", "UPI/Merchant pay"),
        (11, 52, "ACC-3003", "ACC-6001", 4500.0, "UPI", "counter purchase"),
        (12, 5, "ACC-4002", "ACC-6005", 12000.0, "IMPS", "supplier settlement"),
        (12, 9, "ACC-4001", "ACC-6004", 6200.0, "NEFT", "stock payment"),
        (12, 20, "ACC-4001", "ACC-9001", 70000.0, "ATM", "ATM Cash Withdrawal"),
        (12, 35, "ACC-4002", "ACC-9001", 90000.0, "ATM", "ATM Cash Withdrawal"),
    ]
    for hr, mn, src, dst, amt, ch, narr in ring1_events:
        emit(src, dst, amt, ch, d1.replace(hour=hr, minute=mn), narr)

    # 6 more small unrelated transactions into ACC-2002, ACC-2003, ACC-3003 in the following week
    noise_ring1 = [
        ("ACC-7012", "ACC-2002", 650.0, "UPI", datetime(2026, 12, 8, 18, 15, tzinfo=IST), "UPI/Split bill"),
        ("ACC-7045", "ACC-2002", 1450.0, "UPI", datetime(2026, 12, 9, 11, 20, tzinfo=IST), "UPI/Refund"),
        ("ACC-7088", "ACC-2003", 820.0, "UPI", datetime(2026, 12, 8, 20, 40, tzinfo=IST), "UPI/Cab share"),
        ("ACC-7134", "ACC-2003", 2100.0, "IMPS", datetime(2026, 12, 9, 14, 10, tzinfo=IST), "IMPS/Reimbursement"),
        ("ACC-7190", "ACC-3003", 490.0, "UPI", datetime(2026, 12, 9, 9, 35, tzinfo=IST), "UPI/Lunch split"),
        ("ACC-7225", "ACC-3003", 1850.0, "UPI", datetime(2026, 12, 9, 19, 50, tzinfo=IST), "UPI/Group gift"),
    ]
    for src, dst, amt, ch, ts, narr in noise_ring1:
        emit(src, dst, amt, ch, ts, narr)

    # 3 unrelated ordinary transactions out of ACC-6001 and ACC-6002 inside the same 48h window
    decoy_48h = [
        ("ACC-6001", "ACC-7050", 4200.0, "UPI", datetime(2026, 12, 8, 13, 10, tzinfo=IST), "UPI/Local dairy supply"),
        ("ACC-6001", "ACC-7111", 6800.0, "NEFT", datetime(2026, 12, 9, 10, 45, tzinfo=IST), "NEFT/Packaging vendor"),
        ("ACC-6002", "ACC-7204", 3150.0, "UPI", datetime(2026, 12, 8, 16, 25, tzinfo=IST), "UPI/Software subscription"),
    ]
    for src, dst, amt, ch, ts, narr in decoy_48h:
        emit(src, dst, amt, ch, ts, narr)

    # ACC-2001 pre-incident history: ~9 earlier small incoming (2,000 to 18,000) from 4 unrelated
    # population accounts between 2026-11-20 and 2026-12-06, plus 8 small outgoing payments
    pre_senders = ["ACC-7019", "ACC-7063", "ACC-7142", "ACC-7288"]
    pre_in_times = [
        datetime(2026, 11, 20, 11, 15, tzinfo=IST),
        datetime(2026, 11, 22, 16, 40, tzinfo=IST),
        datetime(2026, 11, 24, 9, 50, tzinfo=IST),
        datetime(2026, 11, 26, 14, 20, tzinfo=IST),
        datetime(2026, 11, 28, 18, 5, tzinfo=IST),
        datetime(2026, 11, 30, 12, 30, tzinfo=IST),
        datetime(2026, 12, 2, 15, 10, tzinfo=IST),
        datetime(2026, 12, 4, 10, 45, tzinfo=IST),
        datetime(2026, 12, 6, 17, 25, tzinfo=IST),
    ]
    for idx, ts in enumerate(pre_in_times):
        sender = pre_senders[idx % len(pre_senders)]
        amt = float(rng.randint(20, 180) * 100)
        emit(sender, "ACC-2001", amt, rng.choice(["UPI", "IMPS"]), ts, "UPI/P2P/Transfer")

    pre_out_receivers = ["ACC-7031", "ACC-7099", "ACC-7175", "ACC-7310", "ACC-6001"]
    pre_out_times = [
        datetime(2026, 11, 21, 13, 10, tzinfo=IST),
        datetime(2026, 11, 23, 19, 30, tzinfo=IST),
        datetime(2026, 11, 25, 10, 15, tzinfo=IST),
        datetime(2026, 11, 27, 20, 5, tzinfo=IST),
        datetime(2026, 11, 29, 14, 50, tzinfo=IST),
        datetime(2026, 12, 1, 18, 20, tzinfo=IST),
        datetime(2026, 12, 3, 12, 5, tzinfo=IST),
        datetime(2026, 12, 5, 16, 40, tzinfo=IST),
    ]
    for idx, ts in enumerate(pre_out_times):
        recv = pre_out_receivers[idx % len(pre_out_receivers)]
        amt = float(rng.randint(8, 95) * 100)
        emit("ACC-2001", recv, amt, "UPI", ts, "UPI/Merchant & P2P")

    # 2. RING 2 EXACT TIMELINE (2026-11-27 to 2026-11-28)
    ring2_events = [
        (datetime(2026, 11, 27, 15, 40, tzinfo=IST), "ACC-1002", "ACC-2101", 60000.0, "IMPS", "IMPS/Job security deposit"),
        (datetime(2026, 11, 27, 16, 5, tzinfo=IST), "ACC-2101", "ACC-2102", 58500.0, "IMPS", "IMPS/Transfer"),
        (datetime(2026, 11, 27, 18, 22, tzinfo=IST), "ACC-2102", "ACC-2103", 55000.0, "NEFT", "NEFT/Consultancy"),
        (datetime(2026, 11, 28, 9, 15, tzinfo=IST), "ACC-2103", "ACC-2104", 52000.0, "IMPS", "IMPS/Service fee"),
        (datetime(2026, 11, 28, 11, 40, tzinfo=IST), "ACC-2104", "ACC-4101", 49000.0, "NEFT", "NEFT/Vendor payout"),
        (datetime(2026, 11, 28, 17, 10, tzinfo=IST), "ACC-4101", "ACC-9001", 45000.0, "ATM", "ATM Cash Withdrawal"),
    ]
    for ts, src, dst, amt, ch, narr in ring2_events:
        emit(src, dst, amt, ch, ts, narr)

    # 3. UNWITTING TIMELINE & CASE 3 TASK-SCAM HOP
    unwitting_cycles = [
        (datetime(2026, 11, 16, 14, 10, tzinfo=IST), 9000.0, 8200.0, 14),
        (datetime(2026, 11, 23, 16, 25, tzinfo=IST), 11000.0, 10300.0, 19),
        (datetime(2026, 11, 30, 11, 40, tzinfo=IST), 8500.0, 7900.0, 12),
        (datetime(2026, 12, 7, 15, 5, tzinfo=IST), 12000.0, 11100.0, 21),
    ]
    for ts_in, amt_in, amt_out, lag_mins in unwitting_cycles:
        emit("ACC-5002", "ACC-5001", amt_in, "UPI", ts_in, "UPI/Task commission")
        emit(
            "ACC-5001",
            "ACC-3001",
            amt_out,
            "UPI",
            ts_in + timedelta(minutes=lag_mins),
            "UPI/P2P/Forward",
        )

    # Case 3 incident (2026-12-04): Rekha Devi -> Sathish V -> Arun Prakash -> Karthik R
    emit(
        "ACC-1003",
        "ACC-5002",
        30000.0,
        "UPI",
        datetime(2026, 12, 4, 11, 0, tzinfo=IST),
        "UPI/Task coordinator deposit",
    )
    emit(
        "ACC-5002",
        "ACC-5001",
        28500.0,
        "IMPS",
        datetime(2026, 12, 4, 11, 26, tzinfo=IST),
        "IMPS/Task payout allocation",
    )
    emit(
        "ACC-5001",
        "ACC-3001",
        27000.0,
        "IMPS",
        datetime(2026, 12, 4, 11, 51, tzinfo=IST),
        "IMPS/Merchant settlement",
    )

    # ACC-5001 small everyday spends at ACC-6001
    for day_offset in [3, 9, 15, 21, 26]:
        ts_spend = WINDOW_START + timedelta(days=day_offset, hours=18, minutes=rng.randint(5, 50))
        emit(
            "ACC-5001",
            "ACC-6001",
            float(rng.randint(120, 480)),
            "UPI",
            ts_spend,
            "UPI/Sri Lakshmi Stores",
        )

    # 4. DECOY ACCOUNTS ACTIVITY
    # ACC-6001 Sri Lakshmi Stores: ~320 small customer payments across window + 24 supplier transfers
    total_window_mins = int((WINDOW_END - WINDOW_START).total_seconds() // 60)
    for _ in range(320):
        cust = f"ACC-{rng.randint(7000, 7399)}"
        offset_min = rng.randint(0, total_window_mins)
        ts = WINDOW_START + timedelta(minutes=offset_min)
        ts = ts.replace(hour=rng.randint(8, 21), minute=rng.randint(0, 59))
        if ts > WINDOW_END:
            ts = WINDOW_END - timedelta(minutes=rng.randint(10, 120))
        amt = float(rng.randint(85, 2400))
        emit(cust, "ACC-6001", amt, rng.choice(["UPI", "UPI", "CARD"]), ts, "POS/QR Retail sale")

    suppliers = ["ACC-7010", "ACC-7055", "ACC-7120", "ACC-7188", "ACC-7240", "ACC-7315"]
    for i in range(24):
        day_idx = min(29, int(i * 1.2) + 1)
        ts = WINDOW_START + timedelta(days=day_idx, hours=rng.randint(10, 16), minutes=rng.randint(0, 55))
        if ts > WINDOW_END:
            ts = WINDOW_END - timedelta(hours=3)
        emit(
            "ACC-6001",
            suppliers[i % len(suppliers)],
            float(rng.randint(14000, 48000)),
            "NEFT",
            ts,
            "NEFT/Wholesale stock invoice",
        )

    # ACC-6002 Nandhini Freelance Design: 3 foreign clients monthly -> moves to ACC-6003 within a few days
    foreign_inflows = [
        (datetime(2026, 11, 14, 15, 20, tzinfo=IST), "ACC-8101", 84000.0, 3),
        (datetime(2026, 11, 21, 17, 45, tzinfo=IST), "ACC-8102", 62500.0, 2),
        (datetime(2026, 12, 2, 14, 10, tzinfo=IST), "ACC-8103", 91000.0, 4),
    ]
    for ts_in, client_acc, amt_in, delay_days in foreign_inflows:
        emit(client_acc, "ACC-6002", amt_in, "NEFT", ts_in, "SWIFT/NEFT Export invoice")
        ts_sweep = ts_in + timedelta(days=delay_days, hours=2)
        emit(
            "ACC-6002",
            "ACC-6003",
            round(amt_in * 0.85, 2),
            "IMPS",
            ts_sweep,
            "IMPS/Self savings transfer",
        )

    # Decoy false-positive merchants ACC-6004 & ACC-6005 normal business activity
    for _ in range(45):
        cust = f"ACC-{rng.randint(7000, 7399)}"
        ts = WINDOW_START + timedelta(
            days=rng.randint(0, 29),
            hours=rng.randint(10, 20),
            minutes=rng.randint(0, 59),
        )
        emit(cust, "ACC-6004", float(rng.randint(900, 12500)), rng.choice(["UPI", "CARD"]), ts, "Retail order")
        ts2 = WINDOW_START + timedelta(
            days=rng.randint(0, 29),
            hours=rng.randint(10, 19),
            minutes=rng.randint(0, 59),
        )
        emit(cust, "ACC-6005", float(rng.randint(1500, 18500)), rng.choice(["UPI", "NEFT", "CARD"]), ts2, "Textile order")

    # 5. POPULATION BACKGROUND (~2600 transactions across the window)
    salaried_indices = list(range(0, 260))
    for idx in salaried_indices:
        emp_acc = f"ACC-{7000 + idx}"
        pay_day = datetime(2026, 11, 30, 9, 0, tzinfo=IST) if idx % 2 == 0 else datetime(2026, 12, 1, 9, 30, tzinfo=IST)
        ts = pay_day + timedelta(minutes=rng.randint(0, 240))
        salary = float(rng.randint(240, 950) * 100)
        emit("ACC-8001", emp_acc, salary, "NEFT", ts, "NEFT/Salary Credit Nov 2026")

    for idx in range(0, 180):
        tenant = f"ACC-{7000 + idx}"
        landlord = f"ACC-{7200 + (idx % 180)}"
        ts = datetime(2026, 12, 1, 10, 0, tzinfo=IST) + timedelta(
            days=rng.randint(0, 4),
            hours=rng.randint(0, 9),
            minutes=rng.randint(0, 59),
        )
        rent = float(rng.randint(85, 380) * 100)
        emit(tenant, landlord, rent, rng.choice(["NEFT", "IMPS", "UPI"]), ts, "Monthly house rent")

    merchant_accs = [f"ACC-{7000 + i}" for i in range(0, 396, 9)]
    remaining_bg = 2600 - (len(salaried_indices) + 180)
    channels_weighted = ["UPI", "UPI", "UPI", "CARD", "IMPS", "ATM", "NEFT"]
    for _ in range(remaining_bg):
        src_idx = rng.randint(0, 399)
        src = f"ACC-{7000 + src_idx}"
        ch = rng.choice(channels_weighted)
        if ch == "ATM":
            dst = "ACC-9001"
            amt = float(rng.choice([1000, 2000, 2500, 3000, 4000, 5000, 8000, 10000]))
            narr = "ATM Cash Withdrawal"
        elif ch == "CARD":
            dst = rng.choice(merchant_accs)
            if dst == src:
                dst = "ACC-6001"
            amt = float(rng.randint(250, 9800))
            narr = "POS Card Purchase"
        else:
            if rng.random() < 0.45:
                dst = rng.choice(merchant_accs)
            else:
                dst_idx = (src_idx + rng.randint(1, 399)) % 400
                dst = f"ACC-{7000 + dst_idx}"
            if dst == src:
                dst = "ACC-7001"
            if rng.random() < 0.90:
                amt = float(rng.randint(150, 14800))
            else:
                amt = float(rng.randint(15000, 65000))
            narr = "UPI/Merchant & P2P" if ch == "UPI" else f"{ch}/Transfer"

        ts = WINDOW_START + timedelta(
            days=rng.randint(0, 29),
            hours=rng.randint(6, 22),
            minutes=rng.randint(0, 59),
        )
        if ts > WINDOW_END:
            ts = WINDOW_END - timedelta(minutes=rng.randint(1, 60))
        emit(src, dst, amt, ch, ts, narr)

    return txs


def _build_users() -> list[Any]:
    password_hash = hash_password(DEFAULT_PASSWORD)
    users: list[Any] = []
    now_ist = _naive_ist(datetime(2026, 11, 10, 9, 0, tzinfo=IST))
    for u in DEMO_USERS:
        raw = {
            "email": u["email"],
            "name": u["name"],
            "full_name": u["name"],
            "role": u["role"],
            "hashed_password": password_hash,
            "password_hash": password_hash,
            "is_active": True,
            "created_at": now_ist,
        }
        users.append(models.User(**_filter_model_kwargs(models.User, raw)))
    return users


def _build_cases() -> list[Any]:
    case_specs = [
        {
            "reference": "MR-2026-0001",
            "case_ref": "MR-2026-0001",
            "case_number": "MR-2026-0001",
            "victim_account_id": "ACC-1001",
            "victim_id": "ACC-1001",
            "victim_name": "Priya Raghavan",
            "first_receiver_id": "ACC-2001",
            "first_receiver": "ACC-2001",
            "suspect_account_id": "ACC-2001",
            "reported_amount": 185000.0,
            "amount": 185000.0,
            "incident_at": _naive_ist(datetime(2026, 12, 8, 10, 12, tzinfo=IST)),
            "reported_at": _naive_ist(datetime(2026, 12, 8, 14, 30, tzinfo=IST)),
            "created_at": _naive_ist(datetime(2026, 12, 8, 14, 30, tzinfo=IST)),
            "status": "open",
            "priority": "high",
            "created_by": "analyst@traceguard.demo",
            "assigned_to": "analyst@traceguard.demo",
            "narrative": (
                "Victim reports a fake investment scheme: two UPI transfers to an account "
                "introduced by a Telegram group. Money left within minutes."
            ),
            "summary": (
                "Victim reports a fake investment scheme: two UPI transfers to an account "
                "introduced by a Telegram group. Money left within minutes."
            ),
        },
        {
            "reference": "MR-2026-0002",
            "case_ref": "MR-2026-0002",
            "case_number": "MR-2026-0002",
            "victim_account_id": "ACC-1002",
            "victim_id": "ACC-1002",
            "victim_name": "Mohan Raj",
            "first_receiver_id": "ACC-2101",
            "first_receiver": "ACC-2101",
            "suspect_account_id": "ACC-2101",
            "reported_amount": 60000.0,
            "amount": 60000.0,
            "incident_at": _naive_ist(datetime(2026, 11, 27, 15, 40, tzinfo=IST)),
            "reported_at": _naive_ist(datetime(2026, 11, 29, 10, 5, tzinfo=IST)),
            "created_at": _naive_ist(datetime(2026, 11, 29, 10, 5, tzinfo=IST)),
            "status": "open",
            "priority": "medium",
            "created_by": "analyst@traceguard.demo",
            "assigned_to": "analyst@traceguard.demo",
            "narrative": "Victim reports a fake job offer asking for a refundable deposit.",
            "summary": "Victim reports a fake job offer asking for a refundable deposit.",
        },
        {
            "reference": "MR-2026-0003",
            "case_ref": "MR-2026-0003",
            "case_number": "MR-2026-0003",
            "victim_account_id": "ACC-1003",
            "victim_id": "ACC-1003",
            "victim_name": "Rekha Devi",
            "first_receiver_id": "ACC-5002",
            "first_receiver": "ACC-5002",
            "suspect_account_id": "ACC-5002",
            "reported_amount": 30000.0,
            "amount": 30000.0,
            "incident_at": _naive_ist(datetime(2026, 12, 4, 11, 0, tzinfo=IST)),
            "reported_at": _naive_ist(datetime(2026, 12, 4, 18, 20, tzinfo=IST)),
            "created_at": _naive_ist(datetime(2026, 12, 4, 18, 20, tzinfo=IST)),
            "status": "open",
            "priority": "medium",
            "created_by": "analyst@traceguard.demo",
            "assigned_to": "analyst@traceguard.demo",
            "narrative": (
                "Victim reports a work-from-home task scam: a refundable deposit paid to a "
                "coordinator who promised daily payouts."
            ),
            "summary": (
                "Victim reports a work-from-home task scam: a refundable deposit paid to a "
                "coordinator who promised daily payouts."
            ),
        },
    ]
    return [models.Case(**_filter_model_kwargs(models.Case, spec)) for spec in case_specs]


def _current_counts(db: Any) -> dict[str, int]:
    return {
        "accounts": int(db.scalar(select(func.count()).select_from(models.Account)) or 0),
        "transactions": int(db.scalar(select(func.count()).select_from(models.Transaction)) or 0),
        "users": int(db.scalar(select(func.count()).select_from(models.User)) or 0),
        "cases": int(db.scalar(select(func.count()).select_from(models.Case)) or 0),
    }


def seed_database(reset: bool = True) -> dict[str, int]:
    rng = random.Random(20261208)

    with session_scope() as db:
        if reset:
            base_meta = models.Account.metadata
            for table in reversed(base_meta.sorted_tables):
                db.execute(delete(table))
            db.flush()

        accounts = _build_accounts(rng)
        transactions = _build_transactions(rng)
        users = _build_users()
        cases = _build_cases()

        db.add_all(accounts)
        db.flush()
        db.add_all(transactions)
        db.add_all(users)
        db.add_all(cases)
        db.flush()

        return {
            "accounts": len(accounts),
            "transactions": len(transactions),
            "users": len(users),
            "cases": len(cases),
        }


def ensure_seed() -> dict[str, int]:
    with session_scope() as db:
        user_count = int(db.scalar(select(func.count()).select_from(models.User)) or 0)
        if user_count > 0:
            return _current_counts(db)

    return seed_database(reset=False)
