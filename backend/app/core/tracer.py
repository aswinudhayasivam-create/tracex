from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import TRACE_DEPTH, TRACE_WINDOW_HOURS
from backend.app.models import Account, Case, Transaction


@dataclass
class TrailNode:
    account_id: str
    hop: int
    tainted_in: float
    tainted_out: float
    in_amount: float
    out_amount: float
    txn_count: int
    first_seen: datetime | None
    last_seen: datetime | None
    role_on_trail: str


@dataclass
class TrailEdge:
    source: str
    target: str
    amount: float
    ts: datetime
    channel: str
    tainted_amount: float


@dataclass
class TrailGraph:
    case_id: int
    nodes: dict[str, TrailNode]
    edges: list[TrailEdge]
    totals: dict[str, Any]


def _first_attr(obj, names):
    for name in names:
        value = getattr(obj, name, None)
        if value is not None:
            return value
    raise AttributeError(f"none of {names} present on {type(obj).__name__}")


def _column(model, names):
    for name in names:
        col = getattr(model, name, None)
        if col is not None:
            return col
    raise AttributeError(f"none of {names} present on {model.__name__}")


def _tx_timestamp(tx: Transaction) -> datetime:
    return _first_attr(tx, ("ts", "timestamp", "occurred_at", "created_at"))


def _tx_source(tx: Transaction) -> str:
    return _first_attr(tx, ("sender_id", "from_account_id", "source_account_id"))


def _tx_target(tx: Transaction) -> str:
    return _first_attr(tx, ("receiver_id", "to_account_id", "target_account_id"))


def _acc_id(acc: Account) -> str:
    return getattr(acc, "id", None) or getattr(acc, "account_id")


def build_trail(
    db: Session,
    case: Case,
    depth: int = TRACE_DEPTH,
    window_hours: int = TRACE_WINDOW_HOURS,
) -> TrailGraph:
    victim_id = getattr(case, "victim_account_id", None) or getattr(case, "victim_id")
    first_receiver_id = getattr(case, "first_receiver_id", None) or getattr(case, "first_receiver")
    case_id = getattr(case, "id", 0)

    first_receiver = db.scalar(select(Account).where(Account.id == first_receiver_id))
    if first_receiver is None:
        raise ValueError("first receiver is not a known account")

    window_start: datetime = case.incident_at
    window_end: datetime = window_start + timedelta(hours=window_hours)

    ts_col = _column(Transaction, ("ts", "timestamp", "occurred_at"))
    tx_rows = list(
        db.scalars(
            select(Transaction)
            .where(ts_col >= window_start, ts_col <= window_end)
            .order_by(ts_col.asc())
        ).all()
    )

    outgoing_by_acc: dict[str, list[Transaction]] = defaultdict(list)
    for tx in tx_rows:
        outgoing_by_acc[_tx_source(tx)].append(tx)

    for acc in outgoing_by_acc:
        outgoing_by_acc[acc].sort(key=lambda t: (_tx_timestamp(t), _tx_target(t), float(t.amount)))

    hops: dict[str, int] = {victim_id: 0, first_receiver_id: 1}
    raw_edges: list[tuple[str, str, float, datetime, str]] = []

    # Root outgoing edges: only victim -> first_receiver inside the window
    for tx in outgoing_by_acc.get(victim_id, []):
        if _tx_target(tx) == first_receiver_id:
            raw_edges.append(
                (
                    victim_id,
                    first_receiver_id,
                    round(float(tx.amount), 2),
                    _tx_timestamp(tx),
                    str(tx.channel),
                )
            )

    # BFS from first_receiver up to `depth` hops
    queue: deque[str] = deque([first_receiver_id])
    expanded: set[str] = {victim_id}

    while queue:
        u = queue.popleft()
        if u in expanded:
            continue
        expanded.add(u)
        u_hop = hops[u]

        for tx in outgoing_by_acc.get(u, []):
            v = _tx_target(tx)
            if v == u:
                continue
            if v not in hops:
                if u_hop < depth:
                    hops[v] = u_hop + 1
                    raw_edges.append(
                        (
                            u,
                            v,
                            round(float(tx.amount), 2),
                            _tx_timestamp(tx),
                            str(tx.channel),
                        )
                    )
                    if hops[v] <= depth:
                        queue.append(v)
            else:
                # Both ends are already in the graph -> keep edge so loops/cross-links are visible
                if v != victim_id:
                    raw_edges.append(
                        (
                            u,
                            v,
                            round(float(tx.amount), 2),
                            _tx_timestamp(tx),
                            str(tx.channel),
                        )
                    )

    raw_edges.sort(key=lambda e: (e[3], e[0], e[1], e[2]))

    in_amount_map: dict[str, float] = defaultdict(float)
    out_amount_map: dict[str, float] = defaultdict(float)
    txn_count_map: dict[str, int] = defaultdict(int)
    first_seen_map: dict[str, datetime] = {}
    last_seen_map: dict[str, datetime] = {}
    out_edge_indices: dict[str, list[int]] = defaultdict(list)
    in_edge_indices: dict[str, list[int]] = defaultdict(list)

    for idx, (src, dst, amt, ts, _) in enumerate(raw_edges):
        out_amount_map[src] += amt
        in_amount_map[dst] += amt
        txn_count_map[src] += 1
        txn_count_map[dst] += 1
        out_edge_indices[src].append(idx)
        in_edge_indices[dst].append(idx)

        if src not in first_seen_map or ts < first_seen_map[src]:
            first_seen_map[src] = ts
        if src not in last_seen_map or ts > last_seen_map[src]:
            last_seen_map[src] = ts
        if dst not in first_seen_map or ts < first_seen_map[dst]:
            first_seen_map[dst] = ts
        if dst not in last_seen_map or ts > last_seen_map[dst]:
            last_seen_map[dst] = ts

    # Propagate tainted amounts in hop order
    edge_tainted: list[float] = [0.0] * len(raw_edges)
    tainted_in_map: dict[str, float] = defaultdict(float)
    tainted_out_map: dict[str, float] = defaultdict(float)

    victim_out_total = sum(raw_edges[i][2] for i in out_edge_indices.get(victim_id, []))
    tainted_in_map[victim_id] = round(victim_out_total, 2)

    ordered_nodes = sorted(hops.keys(), key=lambda acc: (hops[acc], acc))
    for acc in ordered_nodes:
        if acc == victim_id:
            t_in = round(victim_out_total, 2)
        else:
            raw_t_in = sum(edge_tainted[i] for i in in_edge_indices.get(acc, []))
            t_in = round(min(raw_t_in, in_amount_map[acc]), 2)
        tainted_in_map[acc] = t_in

        acc_out_indices = sorted(
            out_edge_indices.get(acc, []),
            key=lambda i: (raw_edges[i][3], raw_edges[i][1], raw_edges[i][2]),
        )
        total_out = out_amount_map[acc]
        if not acc_out_indices or total_out <= 0 or t_in <= 0:
            tainted_out_map[acc] = 0.0
            continue

        t_out = round(min(t_in, total_out), 2)
        tainted_out_map[acc] = t_out

        allocated = 0.0
        for pos, edge_idx in enumerate(acc_out_indices):
            amt = raw_edges[edge_idx][2]
            if pos == len(acc_out_indices) - 1:
                share = round(max(0.0, t_out - allocated), 2)
            else:
                share = round(t_out * (amt / total_out), 2)
                if allocated + share > t_out:
                    share = round(max(0.0, t_out - allocated), 2)
            edge_tainted[edge_idx] = share
            allocated = round(allocated + share, 2)

    # Recompute final tainted_in after any cycle edges so reported node totals match edge sums
    for acc in ordered_nodes:
        if acc == victim_id:
            continue
        raw_t_in = sum(edge_tainted[i] for i in in_edge_indices.get(acc, []))
        tainted_in_map[acc] = round(min(raw_t_in, in_amount_map[acc]), 2)

    trail_edges: list[TrailEdge] = [
        TrailEdge(
            source=src,
            target=dst,
            amount=round(amt, 2),
            ts=ts,
            channel=ch,
            tainted_amount=round(edge_tainted[idx], 2),
        )
        for idx, (src, dst, amt, ts, ch) in enumerate(raw_edges)
    ]

    nodes: dict[str, TrailNode] = {}
    for acc in ordered_nodes:
        hop = hops[acc]
        has_outgoing_in_window = len(outgoing_by_acc.get(acc, [])) > 0
        receives_from_deep = any(hops[raw_edges[i][0]] >= 2 for i in in_edge_indices.get(acc, []))

        if hop == 0:
            role = "victim"
        elif hop == 1:
            role = "entry"
        elif (not has_outgoing_in_window) and receives_from_deep:
            role = "cashout"
        else:
            role = "transit"

        nodes[acc] = TrailNode(
            account_id=acc,
            hop=hop,
            tainted_in=round(tainted_in_map[acc], 2),
            tainted_out=round(tainted_out_map[acc], 2),
            in_amount=round(in_amount_map[acc], 2),
            out_amount=round(out_amount_map[acc], 2),
            txn_count=int(txn_count_map[acc]),
            first_seen=first_seen_map.get(acc),
            last_seen=last_seen_map.get(acc),
            role_on_trail=role,
        )

    max_hop = max((n.hop for n in nodes.values()), default=0)
    hop_counts: dict[int, int] = defaultdict(int)
    for n in nodes.values():
        if n.hop >= 1:
            hop_counts[n.hop] += 1
    if hop_counts:
        largest_hop = max(hop_counts.keys(), key=lambda h: (hop_counts[h], -h))
    else:
        largest_hop = 0

    totals = {
        "traced_accounts": len(nodes),
        "hops": max_hop,
        "total_tainted": round(victim_out_total, 2),
        "largest_hop": largest_hop,
        "window_start": window_start,
        "window_end": window_end,
    }

    return TrailGraph(
        case_id=case_id,
        nodes=nodes,
        edges=trail_edges,
        totals=totals,
    )


def trail_to_networkx(trail: TrailGraph) -> nx.DiGraph:
    graph = nx.DiGraph()
    for acc_id, node in trail.nodes.items():
        graph.add_node(
            acc_id,
            hop=node.hop,
            tainted_in=node.tainted_in,
            role=node.role_on_trail,
        )
    for edge in trail.edges:
        if graph.has_edge(edge.source, edge.target):
            existing = graph[edge.source][edge.target]
            existing["amount"] = round(existing["amount"] + edge.amount, 2)
            existing["tainted_amount"] = round(existing["tainted_amount"] + edge.tainted_amount, 2)
            if edge.ts < existing["ts"]:
                existing["ts"] = edge.ts
        else:
            graph.add_edge(
                edge.source,
                edge.target,
                amount=edge.amount,
                tainted_amount=edge.tainted_amount,
                ts=edge.ts,
            )
    return graph


def detect_cycles(trail: TrailGraph) -> list[list[str]]:
    graph = trail_to_networkx(trail)
    raw_cycles = [c for c in nx.simple_cycles(graph) if len(c) >= 2]
    normalized: list[list[str]] = []
    for cycle in raw_cycles:
        min_idx = min(range(len(cycle)), key=lambda i: cycle[i])
        rotated = cycle[min_idx:] + cycle[:min_idx]
        normalized.append(rotated)
    normalized.sort(key=lambda c: (len(c), c))
    return normalized
