from datetime import datetime, timezone
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _to_aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)



# Incoming times match what the database returns; outgoing times carry the UTC offset.
InputDateTime = Annotated[datetime, AfterValidator(_to_naive_utc)]
OutputDateTime = Annotated[datetime, AfterValidator(_to_aware_utc)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    email: str
    password: str



class UserOut(ORMModel):
    email: str
    name: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CaseCreate(BaseModel):
    victim_account_id: str = Field(min_length=1, max_length=24)
    victim_name: str = Field(min_length=1, max_length=120)
    first_receiver_id: str = Field(min_length=1, max_length=24)

    reported_amount: float = Field(gt=0, allow_inf_nan=False)
    incident_at: InputDateTime
    narrative: str = ""


class CaseSummary(ORMModel):
    id: int
    reference: str
    victim_name: str
    reported_amount: float
    incident_at: OutputDateTime
    status: str
    created_at: OutputDateTime
    open_decisions: int



class ReasonOut(BaseModel):
    text: str
    direction: str
    feature: str = ""
    impact: float = 0.0


class AccountNodeInTrail(BaseModel):
    account_id: str
    holder_name: str
    bank: str
    account_type: str
    hop: int
    role_on_trail: str
    risk_score: float
    rule_score: float = 0.0
    rule_tier: str = ""
    rule_tier_label: str = ""
    reason_source: str = "model"
    false_positive_note: str | None = None
    tier: str
    tier_label: str
    recommended_action: str
    action_label: str = ""
    action_detail: str = ""
    requires_approval: bool = False
    priority: int = 0

    fairness_tag: str | None = None
    fairness_note: str | None = None
    decision: Any = None
    reasons: list[ReasonOut]
    tainted_amount: float
    in_amount: float
    out_amount: float
    txn_count: int
    window_in_amount: float = 0.0
    window_out_amount: float = 0.0
    window_txn_count: int = 0
    window_unique_senders: int = 0
    window_unique_receivers: int = 0
    unique_senders: int
    unique_receivers: int


class TrailEdgeOut(BaseModel):
    source: str
    target: str
    amount: float
    ts: OutputDateTime
    channel: str

    tainted_amount: float


class CaseDetail(BaseModel):
    case: CaseSummary
    nodes: list[AccountNodeInTrail]
    edges: list[TrailEdgeOut]
    totals: dict[str, Any]


class DecisionCreate(BaseModel):
    account_id: str = Field(min_length=1, max_length=24)
    chosen_action: str = Field(min_length=1, max_length=20)
    legal_basis: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=1000)



class DecisionOut(ORMModel):
    id: int
    account_id: str
    recommended_action: str
    chosen_action: str
    status: str
    legal_basis: str
    note: str
    risk_score: float
    requested_by: str
    requested_at: OutputDateTime
    decided_by: str | None = None
    decided_at: OutputDateTime | None = None
    decision_note: str



class DecisionNote(BaseModel):
    note: str = Field(default="", max_length=1000)
    legal_basis: str = Field(default="", max_length=500)


class AuditOut(ORMModel):
    id: int
    ts: OutputDateTime
    actor: str
    actor_role: str
    action: str
    entity_type: str
    entity_id: str
    case_id: int | None = None
    detail: str



class PrePaymentRequest(BaseModel):
    payee_account_id: str = Field(min_length=1, max_length=24)
    amount: float = Field(ge=0, allow_inf_nan=False)


class PrePaymentOut(BaseModel):
    payee_account_id: str
    holder_name: str | None = None
    nudge: str
    risk_score: float
    tier: str
    tier_label: str
    reasons: list[ReasonOut]
    known: bool



class ModelCardOut(BaseModel):
    auc: float
    pr_auc: float
    precision: float
    recall: float
    f1: float
    train_rows: int
    test_rows: int
    positives: int
    threshold: float
    trained_at: OutputDateTime
    notes: str
