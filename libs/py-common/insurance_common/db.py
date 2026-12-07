"""Database helpers. Each service owns its own database (database-per-service)."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        if url in ("sqlite://", "sqlite:///:memory:"):
            # Tests: one in-memory database must be shared by every session, so one shared connection.
            return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
        # Local file databases: a connection per session, otherwise event-consumer threads and requests
        # interleave transactions on one connection and roll back each other's writes.
        engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(engine, "connect")
        def _wal(dbapi_connection, _record):  # readers don't block the writer
            dbapi_connection.execute("PRAGMA journal_mode=WAL")

        return engine
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


class Database:
    def __init__(self, url: str, metadata):
        self.engine = make_engine(url)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)
        self.metadata = metadata

    def create_all(self) -> None:
        # NOTE: production should run versioned migrations (Alembic) instead.
        self.metadata.create_all(self.engine)

    def session(self) -> Session:
        return self.SessionLocal()

    def dependency(self) -> Iterator[Session]:
        db = self.SessionLocal()
        try:
            yield db
        finally:
            db.close()
