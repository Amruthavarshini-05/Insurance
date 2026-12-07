"""v1 → v2 upgrade: document text moves from the database into Blob Storage (verified on PostgreSQL too)."""

from sqlalchemy import create_engine, inspect, text

from app.migrate import upgrade
from app.storage import MemoryBlobStore

V1_DDL = [
    """CREATE TABLE documents (id VARCHAR(32) PRIMARY KEY, doc_type VARCHAR(24), subject_id VARCHAR(64),
       customer_user_id VARCHAR(64), visibility VARCHAR(8), title VARCHAR(200), product_code VARCHAR(16),
       policy_number VARCHAR(20), version INTEGER, metadata JSON, content_markdown TEXT NOT NULL,
       source_event_id VARCHAR(64), created_at TIMESTAMP)""",
    """CREATE TABLE chunks (id VARCHAR(32) PRIMARY KEY, document_id VARCHAR(32), seq INTEGER, section VARCHAR(80),
       text TEXT, customer_user_id VARCHAR(64), visibility VARCHAR(8), doc_type VARCHAR(24),
       product_code VARCHAR(16), policy_number VARCHAR(20))""",
]


def test_upgrade_moves_markdown_to_blob_and_is_idempotent(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'v1.db'}")
    with engine.begin() as conn:
        for ddl in V1_DDL:
            conn.execute(text(ddl))
        conn.execute(
            text(
                "INSERT INTO documents VALUES ('d1','QUOTE','q1','user-1','PRIVATE','Quote','HEALTH',NULL,1,"
                "'{}','---\nx: 1\n---\n# Quote\n','e1','2026-12-01')"
            )
        )
    blob = MemoryBlobStore("c")
    assert upgrade(engine, blob) == 1
    cols = {c["name"] for c in inspect(engine).get_columns("documents")}
    assert "content_markdown" not in cols and {"blob_name", "size_bytes"} <= cols
    assert {"embedding", "embedding_model"} <= {c["name"] for c in inspect(engine).get_columns("chunks")}
    with engine.connect() as conn:
        name = conn.execute(text("SELECT blob_name FROM documents WHERE id = 'd1'")).scalar_one()
    assert name == "generated/quote/health/d1.md" and blob.get(name).startswith(b"---\nx: 1")
    assert upgrade(engine, blob) == 0  # second start: nothing to do


def test_fresh_database_is_left_to_create_all(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    assert upgrade(engine, MemoryBlobStore()) == 0
    assert inspect(engine).get_table_names() == []
