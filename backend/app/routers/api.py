from __future__ import annotations

import inspect
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.config import DEMO_NOTICE
from backend.app.core import explain, planner, risk, tracer
from backend.app.core.features import account_features, trail_features
from backend.app.database import get_db
from backend.app.models import (
    Account,
    ActionRequest,
    AuditLog,
    Case,
    PrePaymentCheck,
    Transaction,
    User,
    utcnow,
)
from backend.app.schemas import (
    AccountNodeInTrail,
    AuditOut,
    CaseCreate,
    CaseDetail,
    CaseSummary,
    DecisionCreate,
    DecisionNote,
    DecisionOut,
    LoginRequest,
    ModelCardOut,
    PrePaymentOut,
    PrePaymentRequest,
    ReasonOut,
    TokenResponse,
    TrailEdgeOut,
    UserOut,
)
from backend.app.security import (
    create_token,
    current_user,
    require_roles,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["api"])


def _filter_kwargs(model_cls: Any, data: dict[str, Any]) -> dict[str, Any]:
    cols = set(model_cls.__table__.columns.keys())
    return {k: v for k, v in data.items() if k in cols}


def _issue_token(user: User) -> str:
    sig = inspect.signature(create_token)
    params = list(sig.parameters.values())
    if len(params) == 1:
        param = params[0]
        if param.annotation is str or param.name in {"email", "sub", "subject", "user_id"}:
            return create_token(user.email)
        return create_token(user)
    return create_token(user.email, user.role)


def write_audit(
    db: Session,
    user: User | None,
    action: str,
    entity_type: str,
    entity_id: str | int | None = None,
    case_id: int | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditLog:
    actor = user.email if user is not None else "system"
    actor_role = user.role if user is not None else "system"
    compact_detail = json.dumps(detail or {}, separators=(",", ":"), default=str)
    payload = {
        "actor": actor,
        "actor_role": actor_role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id) if entity_id is not None else None,
        "case_id": case_id,
        "detail": compact_detail,
        "created_at": utcnow(),
    }
    entry = AuditLog(**_filter_kwargs(AuditLog, payload))
    db.add(entry)
    return entry


def _latest_data_timestamp(db: Session) -> datetime:
    ts_col = None
    for _name in ("ts", "timestamp", "occurred_at"):
        ts_col = getattr(Transaction, _name, None)
        if ts_col is not None:
            break
    if ts_col is None:
        return utcnow()
    latest = db.scalar(select(func.max(ts_col)))
    if isinstance(latest, datetime):
        return latest
    return utcnow()


def _case_open_decisions_count(db: Session, case_id: int) -> int:
    count = db.scalar(
        select(func.count())
        .select_from(ActionRequest)
        .where(
            ActionRequest.case_id == case_id,
            ActionRequest.status.in_(["proposed", "pending_approval"]),
        )
    )
    return int(count or 0)


def _case_to_summary(case: Case, open_decisions: int) -> CaseSummary:
    return CaseSummary(
        id=case.id,
        reference=case.reference,
        victim_account_id=case.victim_account_id,
        victim_name=case.victim_name,
        first_receiver_id=case.first_receiver_id,
        reported_amount=float(case.reported_amount),
        incident_at=case.incident_at,
        reported_at=case.reported_at,
        status=case.status,
        narrative=case.narrative,
        created_by=case.created_by,
        created_at=case.created_at,
        open_decisions=open_decisions,
    )


def _decision_to_out(
    req: ActionRequest,
    case_reference: str | None = None,
    holder_name: str | None = None,
) -> DecisionOut:
    data: dict[str, Any] = {
        "id": req.id,
        "case_id": req.case_id,
        "account_id": req.account_id,
        "recommended_action": getattr(req, "recommended_action", req.chosen_action),
        "chosen_action": req.chosen_action,
        "status": req.status,
        "legal_basis": getattr(req, "legal_basis", "") or "",
        "note": getattr(req, "note", "") or "",
        "decision_note": getattr(req, "decision_note", "") or "",
        "risk_score": float(getattr(req, "risk_score", 0.0) or 0.0),
        "proposed_by": getattr(req, "requested_by", "") or "",
        "requested_by": getattr(req, "requested_by", "") or "",
        "decided_by": getattr(req, "decided_by", None),
        "created_at": req.requested_at,
        "requested_at": req.requested_at,
        "decided_at": getattr(req, "decided_at", None),
        "case_reference": case_reference,
        "holder_name": holder_name,
    }
    valid_fields = set(DecisionOut.model_fields.keys())
    return DecisionOut(**{k: v for k, v in data.items() if k in valid_fields})


@router.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "dataset": "synthetic",
        "notice": DEMO_NOTICE,
    }


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        raise HTTPException(status_code=401, detail="Email or password is wrong")

    stored_hash = getattr(user, "hashed_password", None) or getattr(user, "password_hash", "")
    if not verify_password(payload.password, stored_hash):
        raise HTTPException(status_code=401, detail="Email or password is wrong")

    if hasattr(user, "is_active") and not user.is_active:
        raise HTTPException(status_code=401, detail="Email or password is wrong")

    token = _issue_token(user)
    write_audit(
        db,
        user=user,
        action="login",
        entity_type="user",
        entity_id=user.id,
        detail={"email": user.email, "role": user.role},
    )
    db.commit()

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserOut.model_validate(user),
    )


@router.get("/auth/me", response_model=UserOut)
def auth_me(user: User = Depends(current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.get("/cases", response_model=list[CaseSummary])
def list_cases(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> list[CaseSummary]:
    cases = list(
        db.scalars(select(Case).order_by(Case.created_at.desc(), Case.id.desc())).all()
    )
    if not cases:
        return []

    case_ids = [c.id for c in cases]
    open_rows = db.execute(
        select(ActionRequest.case_id, func.count())
        .where(
            ActionRequest.case_id.in_(case_ids),
            ActionRequest.status.in_(["proposed", "pending_approval"]),
        )
        .group_by(ActionRequest.case_id)
    ).all()
    open_map = {int(cid): int(cnt) for cid, cnt in open_rows}

    return [_case_to_summary(c, open_map.get(c.id, 0)) for c in cases]


@router.post("/cases", response_model=CaseSummary)
def create_case(
    payload: CaseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("analyst", "supervisor", "admin")),
) -> CaseSummary:
    payload.victim_account_id = (payload.victim_account_id or "").strip().upper()
    payload.first_receiver_id = (payload.first_receiver_id or "").strip().upper()

    victim = db.scalar(select(Account).where(Account.id == payload.victim_account_id))
    if victim is None:
        raise HTTPException(
            status_code=404,
            detail=f"Victim account {payload.victim_account_id} was not found",
        )

    first_receiver = db.scalar(select(Account).where(Account.id == payload.first_receiver_id))
    if first_receiver is None:
        raise HTTPException(
            status_code=404,
            detail=f"First receiver account {payload.first_receiver_id} was not found",
        )

    if victim.id == first_receiver.id:
        raise HTTPException(
            status_code=400,
            detail="The victim account and the first receiver must be different accounts.",
        )

    if float(payload.reported_amount) > 1e11:
        raise HTTPException(
            status_code=400,
            detail="Reported amount is too large for this demo. Use 1,000 crore rupees or less.",
        )

    incident_at = payload.incident_at.replace(tzinfo=None) if payload.incident_at.tzinfo else payload.incident_at
    if incident_at.replace(tzinfo=timezone.utc) > utcnow():
        raise HTTPException(
            status_code=400,
            detail="The incident time cannot be in the future. Times are UTC.",
        )
    reported_raw = getattr(payload, "reported_at", None) or utcnow()
    reported_at = reported_raw.replace(tzinfo=None) if reported_raw.tzinfo else reported_raw

    victim_name = getattr(payload, "victim_name", None) or victim.holder_name
    case_data = {
        "reference": "MR-PENDING",
        "victim_account_id": victim.id,
        "victim_name": victim_name,
        "first_receiver_id": first_receiver.id,
        "reported_amount": float(payload.reported_amount),
        "incident_at": incident_at,
        "reported_at": reported_at,
        "status": "open",
        "narrative": payload.narrative,
        "created_by": user.email,
    }
    case = Case(**_filter_kwargs(Case, case_data))
    db.add(case)
    db.flush()

    year = incident_at.year if incident_at else utcnow().year
    case.reference = f"MR-{year}-{case.id:04d}"
    db.flush()

    try:
        tracer.build_trail(db, case)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    write_audit(
        db,
        user=user,
        action="case.created",
        entity_type="case",
        entity_id=case.id,
        case_id=case.id,
        detail={
            "reference": case.reference,
            "victim_account_id": case.victim_account_id,
            "first_receiver_id": case.first_receiver_id,
            "reported_amount": case.reported_amount,
        },
    )
    db.commit()
    db.refresh(case)
    return _case_to_summary(case, open_decisions=0)


@router.get("/cases/{case_id}", response_model=CaseDetail)
def get_case_detail(
    case_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> CaseDetail:
    case = db.scalar(select(Case).where(Case.id == case_id))
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} was not found")

    try:
        trail = tracer.build_trail(db, case)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    node_ids = list(trail.nodes.keys())
    accounts = list(db.scalars(select(Account).where(Account.id.in_(node_ids))).all()) if node_ids else []
    account_map: dict[str, Account] = {a.id: a for a in accounts}

    # Latest ActionRequest per account for this case
    req_rows = list(
        db.scalars(
            select(ActionRequest)
            .where(ActionRequest.case_id == case.id)
            .order_by(ActionRequest.requested_at.asc(), ActionRequest.id.asc())
        ).all()
    )
    latest_decision_map: dict[str, ActionRequest] = {}
    for req in req_rows:
        latest_decision_map[req.account_id] = req

    window_end: datetime = trail.totals["window_end"]
    batched_feats = trail_features(db, trail)

    plans: list[dict[str, Any]] = []
    node_meta: dict[str, dict[str, Any]] = {}
    tainted_map: dict[str, float] = {}

    for acc_id, tnode in trail.nodes.items():
        feats = batched_feats.get(acc_id) or account_features(db, acc_id, window_end)
        scored = risk.score_account(db, acc_id, window_end)
        m_score = float(scored["score"])
        r_score = float(risk.rule_score(feats))
        engine = str(scored.get("engine", "model"))
        reasons, reason_source = explain.explain_for_engine(feats, engine=engine, top_k=3)
        rule_tier_key, rule_tier_label = planner.tier_for(r_score)

        acc_obj = account_map.get(acc_id) or {
            "account_id": acc_id,
            "holder_name": acc_id,
            "bank_name": "Unknown",
            "account_type": "savings",
            "account_age_days": feats.get("account_age_days", 0.0),
        }
        plan = planner.plan_account(
            account=acc_obj,
            features=feats,
            score=m_score,
            role_on_trail=tnode.role_on_trail,
            reasons=reasons,
        )
        plans.append(plan)
        tainted_map[acc_id] = float(tnode.tainted_in)
        node_meta[acc_id] = {
            "tnode": tnode,
            "feats": feats,
            "rule_score": r_score,
            "rule_tier": rule_tier_key,
            "rule_tier_label": rule_tier_label,
            "reason_source": reason_source,
            "account": acc_obj,
        }

    ranked_plans = planner.rank_nodes(plans, tainted_map)

    out_nodes: list[AccountNodeInTrail] = []
    for plan in ranked_plans:
        acc_id = str(plan["account_id"])
        meta = node_meta[acc_id]
        tnode = meta["tnode"]
        feats = meta["feats"]
        acc_obj = meta["account"]

        holder_name = (
            acc_obj["holder_name"]
            if isinstance(acc_obj, dict)
            else getattr(acc_obj, "holder_name", acc_id)
        )
        bank = (
            acc_obj["bank_name"]
            if isinstance(acc_obj, dict)
            else getattr(acc_obj, "bank_name", "")
        )
        acc_type = (
            acc_obj["account_type"]
            if isinstance(acc_obj, dict)
            else getattr(acc_obj, "account_type", "")
        )

        raw_decision = latest_decision_map.get(acc_id)
        decision_out = (
            _decision_to_out(raw_decision, case_reference=case.reference, holder_name=holder_name)
            if raw_decision is not None
            else None
        )

        reason_models = [
            ReasonOut(**{k: v for k, v in r.items() if k in ReasonOut.model_fields})
            for r in plan.get("reasons", [])
        ]

        # A false positive the product softens: the rules would act harder than the
        # model does. Showing both tiers is what lets an analyst dismiss it safely.
        tier_order = {"monitor": 0, "verify": 1, "escalate": 2, "hold": 3}
        model_rank = tier_order.get(str(plan["tier"]), 0)
        rule_rank = tier_order.get(str(meta["rule_tier"]), 0)
        softened = rule_rank - model_rank >= 1
        false_positive_note = (
            f"The rules alone would put this account at {meta['rule_tier_label']}, "
            f"but the model scores it {plan['score']:.0f} and clears it. The analyst keeps it at "
            f"{plan['tier_label']} unless something else on the trail says otherwise."
            if softened
            else None
        )

        node_payload: dict[str, Any] = {
            "account_id": acc_id,
            "priority": int(plan["priority"]),
            "risk_score": float(plan["score"]),
            "rule_score": float(meta["rule_score"]),
            "rule_tier": meta["rule_tier"],
            "rule_tier_label": meta["rule_tier_label"],
            "reason_source": meta["reason_source"],
            "tier": plan["tier"],
            "tier_label": plan["tier_label"],
            "recommended_action": plan["recommended_action"],
            "action_label": plan["action_label"],
            "action_detail": plan["action_detail"],
            "requires_approval": bool(plan["requires_approval"]),
            "fairness_tag": plan.get("fairness_tag"),
            "fairness_note": plan.get("fairness_note"),
            "false_positive_note": false_positive_note,
            "reasons": reason_models,
            "tainted_amount": float(tnode.tainted_in),
            "tainted_in": float(tnode.tainted_in),
            "tainted_out": float(tnode.tainted_out),
            "in_amount": float(tnode.in_amount),
            "out_amount": float(tnode.out_amount),
            "txn_count": int(tnode.txn_count),
            "window_in_amount": float(feats.get("in_amount", 0.0)),
            "window_out_amount": float(feats.get("out_amount", 0.0)),
            "window_txn_count": int(round(float(feats.get("in_count", 0)) + float(feats.get("out_count", 0)))),
            "window_unique_senders": int(round(float(feats.get("unique_senders", 0)))),
            "window_unique_receivers": int(round(float(feats.get("unique_receivers", 0)))),
            "unique_senders": int(round(float(feats.get("unique_senders", 0)))),
            "unique_receivers": int(round(float(feats.get("unique_receivers", 0)))),
            "hop": int(tnode.hop),
            "role_on_trail": tnode.role_on_trail,
            "holder_name": holder_name,
            "bank": bank,
            "account_type": acc_type,
            "decision": decision_out,
        }
        valid_node_fields = set(AccountNodeInTrail.model_fields.keys())
        out_nodes.append(
            AccountNodeInTrail(**{k: v for k, v in node_payload.items() if k in valid_node_fields})
        )

    out_edges = [
        TrailEdgeOut(
            source=e.source,
            target=e.target,
            amount=float(e.amount),
            ts=e.ts,
            channel=e.channel,
            tainted_amount=float(e.tainted_amount),
        )
        for e in trail.edges
    ]

    summary = _case_to_summary(case, _case_open_decisions_count(db, case.id))
    detail_payload: dict[str, Any] = {
        **summary.model_dump(),
        "case": summary,
        "nodes": out_nodes,
        "edges": out_edges,
        "totals": trail.totals,
    }
    valid_detail_fields = set(CaseDetail.model_fields.keys())
    return CaseDetail(**{k: v for k, v in detail_payload.items() if k in valid_detail_fields})


@router.post("/cases/{case_id}/decisions", response_model=DecisionOut)
def create_decision(
    case_id: int,
    payload: DecisionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("analyst", "supervisor", "admin")),
) -> DecisionOut:
    case = db.scalar(select(Case).where(Case.id == case_id))
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} was not found")

    payload.account_id = (payload.account_id or "").strip().upper()

    trail = tracer.build_trail(db, case)
    if payload.account_id not in trail.nodes:
        raise HTTPException(
            status_code=400,
            detail=f"Account {payload.account_id} is not on the money trail for case {case.reference}",
        )

    already = db.scalar(
        select(ActionRequest).where(
            ActionRequest.case_id == case.id,
            ActionRequest.account_id == payload.account_id,
        )
    )
    if already is not None:
        raise HTTPException(
            status_code=400,
            detail=(
                f"A decision is already recorded for {payload.account_id} on case "
                f"{case.reference}. A second decision would leave two answers on one account."
            ),
        )

    chosen = payload.chosen_action.strip().lower()
    if chosen not in planner.ACTION_LABELS:
        raise HTTPException(
            status_code=400,
            detail=f"Action '{payload.chosen_action}' is not valid. Choose monitor, verify, escalate or hold.",
        )

    legal_basis = (payload.legal_basis or "").strip() or None
    if chosen == "hold":
        if not legal_basis:
            raise HTTPException(
                status_code=400,
                detail="A hold needs the legal basis recorded",
            )
        status = "pending_approval"
        audit_action = "decision.pending_approval"
    else:
        status = "accepted"
        audit_action = "decision.proposed"

    recommended = getattr(payload, "recommended_action", None) or chosen
    note = (getattr(payload, "note", None) or "").strip() or None

    # Snapshot the score the analyst saw, so the approvals queue shows a real number.
    try:
        decision_score = float(risk.score_account(db, payload.account_id, trail.totals["window_end"])["score"])
    except Exception:  # noqa: BLE001
        decision_score = 0.0

    req_data = {
        "case_id": case.id,
        "account_id": payload.account_id,
        "recommended_action": recommended,
        "chosen_action": chosen,
        "status": status,
        "legal_basis": legal_basis,
        "note": note,
        "requested_by": user.email,
        "requested_at": utcnow(),
        "risk_score": decision_score,
    }
    req = ActionRequest(**_filter_kwargs(ActionRequest, req_data))
    db.add(req)
    db.flush()

    acc = db.scalar(select(Account).where(Account.id == payload.account_id))
    holder_name = acc.holder_name if acc is not None else payload.account_id

    write_audit(
        db,
        user=user,
        action=audit_action,
        entity_type="decision",
        entity_id=req.id,
        case_id=case.id,
        detail={
            "account_id": payload.account_id,
            "chosen_action": chosen,
            "status": status,
            "legal_basis": legal_basis,
        },
    )
    db.commit()
    db.refresh(req)

    return _decision_to_out(req, case_reference=case.reference, holder_name=holder_name)


@router.get("/approvals", response_model=list[DecisionOut])
def list_approvals(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("supervisor", "admin")),
) -> list[DecisionOut]:
    rows = db.execute(
        select(ActionRequest, Case.reference, Account.holder_name)
        .join(Case, Case.id == ActionRequest.case_id)
        .outerjoin(Account, Account.id == ActionRequest.account_id)
        .where(ActionRequest.status == "pending_approval")
        .order_by(ActionRequest.requested_at.desc(), ActionRequest.id.desc())
    ).all()

    return [
        _decision_to_out(req, case_reference=case_ref, holder_name=holder or req.account_id)
        for req, case_ref, holder in rows
    ]


@router.post("/approvals/{decision_id}/approve", response_model=DecisionOut)
def approve_decision(
    decision_id: int,
    payload: DecisionNote,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("supervisor", "admin")),
) -> DecisionOut:
    req = db.scalar(select(ActionRequest).where(ActionRequest.id == decision_id))
    if req is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_id} was not found")
    if req.status != "pending_approval":
        raise HTTPException(
            status_code=400,
            detail=f"Decision {decision_id} is already {req.status.replace('_', ' ')} and cannot be approved again.",
        )
    if (req.requested_by or "").strip().lower() == user.email.strip().lower():
        raise HTTPException(
            status_code=400,
            detail="The person who requested a hold cannot approve it. Sign in as another supervisor.",
        )

    body_basis = (getattr(payload, "legal_basis", None) or "").strip()
    existing_basis = (getattr(req, "legal_basis", None) or "").strip()
    final_basis = body_basis or existing_basis
    if not final_basis:
        raise HTTPException(status_code=400, detail="A hold needs the legal basis recorded")

    req.legal_basis = final_basis
    body_note = (getattr(payload, "note", None) or "").strip()
    if body_note:
        req.note = body_note
    req.status = "approved"
    req.decided_by = user.email
    req.decided_at = utcnow()

    case = db.scalar(select(Case).where(Case.id == req.case_id))
    acc = db.scalar(select(Account).where(Account.id == req.account_id))
    case_ref = case.reference if case is not None else None
    holder = acc.holder_name if acc is not None else req.account_id

    write_audit(
        db,
        user=user,
        action="decision.approved",
        entity_type="decision",
        entity_id=req.id,
        case_id=req.case_id,
        detail={
            "account_id": req.account_id,
            "chosen_action": req.chosen_action,
            "status": "approved",
            "legal_basis": final_basis,
        },
    )
    db.commit()
    db.refresh(req)

    return _decision_to_out(req, case_reference=case_ref, holder_name=holder)


@router.post("/approvals/{decision_id}/reject", response_model=DecisionOut)
def reject_decision(
    decision_id: int,
    payload: DecisionNote,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("supervisor", "admin")),
) -> DecisionOut:
    req = db.scalar(select(ActionRequest).where(ActionRequest.id == decision_id))
    if req is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_id} was not found")
    if req.status != "pending_approval":
        raise HTTPException(
            status_code=400,
            detail=f"Decision {decision_id} is already {req.status.replace('_', ' ')} and cannot be rejected.",
        )

    body_note = (getattr(payload, "note", None) or "").strip()
    if body_note:
        req.note = body_note
    req.status = "rejected"
    req.decided_by = user.email
    req.decided_at = utcnow()

    case = db.scalar(select(Case).where(Case.id == req.case_id))
    acc = db.scalar(select(Account).where(Account.id == req.account_id))
    case_ref = case.reference if case is not None else None
    holder = acc.holder_name if acc is not None else req.account_id

    write_audit(
        db,
        user=user,
        action="decision.rejected",
        entity_type="decision",
        entity_id=req.id,
        case_id=req.case_id,
        detail={
            "account_id": req.account_id,
            "chosen_action": req.chosen_action,
            "status": "rejected",
            "note": req.note,
        },
    )
    db.commit()
    db.refresh(req)

    return _decision_to_out(req, case_reference=case_ref, holder_name=holder)


@router.get("/audit", response_model=list[AuditOut])
def get_audit_log(
    case_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> list[AuditOut]:
    # An analyst may read the trail of decisions on a case they are working;
    # only supervisors and admins can act on approvals.
    if user.role not in {"analyst", "supervisor", "admin", "viewer"}:
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to read the audit log",
        )

    stmt = select(AuditLog)
    if case_id is not None:
        stmt = stmt.where(AuditLog.case_id == case_id)
    stmt = stmt.order_by(AuditLog.ts.desc(), AuditLog.id.desc()).limit(limit)

    rows = list(db.scalars(stmt).all())
    return [AuditOut.model_validate(r) for r in rows]


@router.post("/prepayment/check", response_model=PrePaymentOut)
def prepayment_check(
    payload: PrePaymentRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PrePaymentOut:
    payee_id = (
        getattr(payload, "payee_account_id", None)
        or getattr(payload, "account_id", None)
        or ""
    ).strip().upper()
    amount = float(getattr(payload, "amount", 0.0) or 0.0)

    payee = db.scalar(select(Account).where(Account.id == payee_id))
    if payee is None:
        unknown_reason = ReasonOut(
            feature="account_history",
            value=0.0,
            impact=0.0,
            direction="down",
            text="There is no history on this account in our network.",
        )
        out_data = {
            "payee_account_id": payee_id,
            "holder_name": None,
            "known": False,
            "nudge": "unknown",
            "risk_score": 0.0,
            "tier": "unknown",
            "tier_label": "No history",
            "reasons": [unknown_reason],
        }
        return PrePaymentOut(**{k: v for k, v in out_data.items() if k in PrePaymentOut.model_fields})

    as_of = _latest_data_timestamp(db)
    feats = account_features(db, payee.id, as_of)
    score = float(risk.model_score(feats))

    if score < 40.0:
        nudge = "green"
    elif score < 70.0:
        nudge = "amber"
    else:
        nudge = "red"

    tier_key, tier_label = planner.tier_for(score)
    raw_reasons = explain.explain_account(feats, top_k=3)
    reason_models = [
        ReasonOut(**{k: v for k, v in r.items() if k in ReasonOut.model_fields})
        for r in raw_reasons
    ]

    check_data = {
        "payee_account_id": payee.id,
        "account_id": payee.id,
        "amount": amount,
        "risk_score": score,
        "nudge": nudge,
        "checked_by": user.email,
        "created_at": utcnow(),
    }
    check_row = PrePaymentCheck(**_filter_kwargs(PrePaymentCheck, check_data))
    db.add(check_row)
    db.flush()

    write_audit(
        db,
        user=user,
        action="prepayment.checked",
        entity_type="prepayment_check",
        entity_id=getattr(check_row, "id", payee.id),
        detail={
            "payee_account_id": payee.id,
            "amount": amount,
            "risk_score": score,
            "nudge": nudge,
        },
    )
    db.commit()

    out_data = {
        "payee_account_id": payee.id,
        "holder_name": payee.holder_name,
        "bank": getattr(payee, "bank_name", None),
        "known": True,
        "nudge": nudge,
        "risk_score": score,
        "tier": tier_key,
        "tier_label": tier_label,
        "reasons": reason_models,
    }
    return PrePaymentOut(**{k: v for k, v in out_data.items() if k in PrePaymentOut.model_fields})


@router.get("/model-card", response_model=ModelCardOut)
def get_model_card(user: User = Depends(current_user)) -> ModelCardOut:
    card = risk.model_card()
    metrics = card.get("metrics") or {}
    payload = {
        "auc": metrics.get("roc_auc", 0.0),
        "pr_auc": metrics.get("pr_auc", 0.0),
        "precision": metrics.get("precision", 0.0),
        "recall": metrics.get("recall", 0.0),
        "f1": metrics.get("f1", 0.0),
        "precision_at_10": metrics.get("precision_at_10", 0.0),
        "rule_precision_at_10": metrics.get("rule_precision_at_10", 0.0),
        "train_rows": card.get("train_rows", 0),
        "test_rows": card.get("test_rows", 0),
        "positives": card.get("positives", 0),
        "threshold": card.get("threshold", 0.5),
        "trained_at": card.get("trained_at"),
        "notes": card.get("note", ""),
    }
    return ModelCardOut(**{k: v for k, v in payload.items() if k in ModelCardOut.model_fields})


@router.get("/engines")
def get_engines(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict[str, Any]:
    now = _latest_data_timestamp(db)
    return risk.engine_comparison(db, now)
