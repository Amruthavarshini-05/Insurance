import uuid
from datetime import date, datetime

from insurance_common.timeutil import utcnow
from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _id() -> str:
    return uuid.uuid4().hex


def claim_number() -> str:
    return f"CLM-{utcnow().year}-{uuid.uuid4().hex[:8].upper()}"


class Base(DeclarativeBase):
    pass


class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    claim_number: Mapped[str] = mapped_column(String(20), unique=True, default=claim_number)
    # policy snapshot at filing time
    policy_id: Mapped[str] = mapped_column(String(32), index=True)
    policy_number: Mapped[str] = mapped_column(String(20))
    product_code: Mapped[str] = mapped_column(String(16))
    sum_insured: Mapped[str] = mapped_column(String(20))
    policy_start: Mapped[date] = mapped_column(Date)
    policy_end: Mapped[date] = mapped_column(Date)
    nominee_name: Mapped[str] = mapped_column(String(120))
    customer_user_id: Mapped[str] = mapped_column(String(64), index=True)
    customer_name: Mapped[str] = mapped_column(String(120))
    customer_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    # customer input
    claim_type: Mapped[str] = mapped_column(String(20))
    incident_date: Mapped[date] = mapped_column(Date)
    claimed_amount: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True, default="DRAFT")
    action_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # AI assessment (staff only, BR-CL7)
    ai_recommendation: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_risk_flags: Mapped[list] = mapped_column(JSON, default=list)
    ai_suggested_amount: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ai_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # human decision (BR-CL6)
    decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    approved_amount: Mapped[str | None] = mapped_column(String(20), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_recommendation_at_decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ClaimDocument(Base):
    __tablename__ = "claim_documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    doc_type: Mapped[str] = mapped_column(String(32))
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    blob_name: Mapped[str] = mapped_column(String(400))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)
    read_method: Mapped[str] = mapped_column(String(10), default="none")
    validation_status: Mapped[str] = mapped_column(String(12), default="UNVERIFIED")
    validation_message: Mapped[str] = mapped_column(Text, default="")
    checks: Mapped[list] = mapped_column(JSON, default=list)
    detected_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    extracted: Mapped[dict] = mapped_column(JSON, default=dict)
    ai_notes: Mapped[list] = mapped_column(JSON, default=list)
    text_excerpt: Mapped[str] = mapped_column(Text, default="")


class ClaimHistory(Base):
    __tablename__ = "claim_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
