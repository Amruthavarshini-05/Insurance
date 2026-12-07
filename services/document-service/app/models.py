import uuid
from datetime import datetime

from insurance_common.timeutil import utcnow
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class Document(Base):
    """Metadata only. The document itself lives in Azure Blob Storage (`blob_name`); an uploaded original file
    is kept next to it (`source_blob_name`)."""

    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    doc_type: Mapped[str] = mapped_column(String(24), index=True)
    subject_id: Mapped[str] = mapped_column(String(120), index=True)
    customer_user_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    visibility: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(200))
    product_code: Mapped[str] = mapped_column(String(16))
    policy_number: Mapped[str | None] = mapped_column(String(20), index=True, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    doc_metadata: Mapped[dict] = mapped_column("metadata", JSON)
    blob_name: Mapped[str] = mapped_column(String(300))
    source_blob_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_file: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_content_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    source_event_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="Chunk.seq"
    )


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)
    customer_user_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    visibility: Mapped[str] = mapped_column(String(8))
    doc_type: Mapped[str] = mapped_column(String(24))
    product_code: Mapped[str] = mapped_column(String(16))
    policy_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Normalised vector as JSON: portable across PostgreSQL and SQLite and any embedding size.
    # At large scale (>100k chunks) move to a pgvector column with an HNSW index (docs/01-architecture.md).
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    document: Mapped[Document] = relationship(back_populates="chunks")
