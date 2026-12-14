from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes; they are stored as UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)



class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20), index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)



class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    holder_name: Mapped[str] = mapped_column(String(120))
    bank: Mapped[str] = mapped_column(String(80))
    account_type: Mapped[str] = mapped_column(String(20))
    city: Mapped[str] = mapped_column(String(80), default="Chennai")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    bank_mule_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    is_victim: Mapped[bool] = mapped_column(Boolean, default=False)
    synthetic_group: Mapped[str] = mapped_column(String(40), default="population")

    def age_days(self, at: datetime) -> float:
        elapsed = _as_utc(at) - _as_utc(self.opened_at)

        return max(elapsed.total_seconds() / 86400.0, 0.0)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    sender_id: Mapped[str] = mapped_column(String(24), index=True)
    receiver_id: Mapped[str] = mapped_column(String(24), index=True)
    amount: Mapped[float] = mapped_column(Float)
    channel: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str] = mapped_column(String(40), default="")
    synthetic_group: Mapped[str] = mapped_column(String(40), default="population")



class Case(Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    victim_account_id: Mapped[str] = mapped_column(String(24))
    victim_name: Mapped[str] = mapped_column(String(120))
    first_receiver_id: Mapped[str] = mapped_column(String(24))
    reported_amount: Mapped[float] = mapped_column(Float)
    incident_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    narrative: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_by: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


    decisions: Mapped[list["ActionRequest"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="ActionRequest.id",
    )


class ActionRequest(Base):
    __tablename__ = "action_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(24), index=True)
    recommended_action: Mapped[str] = mapped_column(String(20))
    chosen_action: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(24), default="proposed", index=True)

    legal_basis: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    requested_by: Mapped[str] = mapped_column(String(160))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_by: Mapped[str | None] = mapped_column(String(160), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    decision_note: Mapped[str] = mapped_column(Text, default="")

    case: Mapped["Case"] = relationship(back_populates="decisions")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(160))
    actor_role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[str] = mapped_column(String(40))
    case_id: Mapped[int | None] = mapped_column(Integer, index=True, default=None)
    detail: Mapped[str] = mapped_column(Text, default="")


class PrePaymentCheck(Base):
    __tablename__ = "pre_payment_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    payee_account_id: Mapped[str] = mapped_column(String(24), index=True)

    amount: Mapped[float] = mapped_column(Float, default=0.0)
    nudge: Mapped[str] = mapped_column(String(12))
    risk_score: Mapped[float] = mapped_column(Float)
    reasons: Mapped[str] = mapped_column(Text, default="")
    checked_by: Mapped[str] = mapped_column(String(160), default="")
