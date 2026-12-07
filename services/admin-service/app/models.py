import uuid
from datetime import datetime

from insurance_common.timeutil import utcnow
from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class PolicyReview(Base):
    __tablename__ = "policy_reviews"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    policy_id: Mapped[str] = mapped_column(String(32), index=True)
    policy_number: Mapped[str] = mapped_column(String(20))
    decision: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_user_id: Mapped[str] = mapped_column(String(64))
    resulting_status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Campaign(Base):
    __tablename__ = "campaigns"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    audience: Mapped[str] = mapped_column(String(16))
    recipient_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    subject: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    channels: Mapped[list] = mapped_column(JSON)
    sent_by: Mapped[str] = mapped_column(String(64))
    notification_id: Mapped[str] = mapped_column(String(64))
    delivered_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EventLog(Base):
    __tablename__ = "event_log"
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(48), index=True)
    producer: Mapped[str] = mapped_column(String(48))
    occurred_at: Mapped[str] = mapped_column(String(40))
    data: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
