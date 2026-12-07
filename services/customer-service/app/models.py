import uuid
from datetime import date, datetime

from insurance_common.timeutil import utcnow
from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(254))
    full_name: Mapped[str] = mapped_column(String(120))
    date_of_birth: Mapped[date] = mapped_column(Date)
    phone: Mapped[str] = mapped_column(String(16))
    address_line: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(80))
    postal_code: Mapped[str] = mapped_column(String(6))
    country: Mapped[str] = mapped_column(String(2), default="IN")
    occupation_class: Mapped[str] = mapped_column(String(8))
    smoker: Mapped[bool] = mapped_column(Boolean, default=False)
    # KYC (BR-K9): NOT_STARTED / PENDING / VERIFIED / REJECTED
    kyc_status: Mapped[str] = mapped_column(String(16), default="NOT_STARTED", server_default="NOT_STARTED")
    kyc_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    kyc_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class KycDocument(Base):
    """One uploaded ID document. The full ID number and the OCR text are never stored (BR-K7)."""

    __tablename__ = "kyc_documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    doc_type: Mapped[str] = mapped_column(String(20))
    slot: Mapped[str] = mapped_column(String(10))
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int] = mapped_column(Integer)
    blob_name: Mapped[str] = mapped_column(String(400))
    read_method: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(14), index=True)  # VERIFIED / REJECTED / NEEDS_REVIEW
    message: Mapped[str] = mapped_column(Text)
    checks: Mapped[list] = mapped_column(JSON, default=list)
    masked_number: Mapped[str | None] = mapped_column(String(24), nullable=True)
    number_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    extracted: Mapped[dict] = mapped_column(JSON, default=dict)
    keywords_found: Mapped[list] = mapped_column(JSON, default=list)
    flags: Mapped[list] = mapped_column(JSON, default=list)
    ai_notes: Mapped[list] = mapped_column(JSON, default=list)
    ai_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


NEW_CUSTOMER_COLUMNS = {
    "kyc_status": "VARCHAR(16) NOT NULL DEFAULT 'NOT_STARTED'",
    "kyc_message": "TEXT",
    "kyc_updated_at": "TIMESTAMP WITH TIME ZONE",
}


def upgrade_schema(engine) -> list[str]:
    """Adds the KYC columns to a customers table created by an earlier version (existing Docker volumes)."""
    existing = {c["name"] for c in inspect(engine).get_columns("customers")}
    added = []
    with engine.begin() as conn:
        for column, ddl in NEW_CUSTOMER_COLUMNS.items():
            if column not in existing:
                conn.execute(text(f"ALTER TABLE customers ADD COLUMN {column} {ddl}"))  # noqa: S608 - fixed names
                added.append(column)
    return added
