"""In-place upgrade of a document_db created by v1 (document text in the database, no embeddings).

Idempotent; runs at every start before create_all:
  1. adds the new columns (blob location, upload info, embedding);
  2. moves each document's Markdown from the database into Azure Blob Storage;
  3. drops the old content_markdown column.
Embeddings for the old chunks are then filled by reindex_stale() in the background.
(Production: replace with versioned Alembic migrations; see docs/03-harness.md.)"""

from insurance_common.audit import log
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

DOCUMENT_COLUMNS = {
    "blob_name": "VARCHAR(300)",
    "source_blob_name": "VARCHAR(300)",
    "source_file": "VARCHAR(200)",
    "source_content_type": "VARCHAR(80)",
    "size_bytes": "INTEGER DEFAULT 0",
    "uploaded_by": "VARCHAR(64)",
}
CHUNK_COLUMNS = {"embedding": "JSON", "embedding_model": "VARCHAR(80)"}


def upgrade(engine: Engine, blob) -> int:
    insp = inspect(engine)
    if "documents" not in insp.get_table_names():
        return 0  # fresh database: create_all builds the current schema
    doc_cols = {c["name"] for c in insp.get_columns("documents")}
    chunk_cols = {c["name"] for c in insp.get_columns("chunks")}
    with engine.begin() as conn:
        for col, typ in DOCUMENT_COLUMNS.items():
            if col not in doc_cols:
                conn.execute(text(f"ALTER TABLE documents ADD COLUMN {col} {typ}"))
        for col, typ in CHUNK_COLUMNS.items():
            if col not in chunk_cols:
                conn.execute(text(f"ALTER TABLE chunks ADD COLUMN {col} {typ}"))
        if engine.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE documents ALTER COLUMN subject_id TYPE VARCHAR(120)"))
            conn.execute(text("ALTER TABLE chunks ALTER COLUMN section TYPE VARCHAR(120)"))
    if "content_markdown" not in doc_cols:
        return 0
    moved = 0
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT id, doc_type, product_code, visibility, version, content_markdown "
                "FROM documents WHERE content_markdown IS NOT NULL"
            )
        ).all()
        for r in rows:
            name = f"generated/{r.doc_type.lower()}/{r.product_code.lower()}/{r.id}.md"
            data = r.content_markdown.encode()
            blob.put(
                name,
                data,
                "text/markdown; charset=utf-8",
                {"doc_id": r.id, "doc_type": r.doc_type, "version": r.version, "visibility": r.visibility},
            )
            conn.execute(
                text("UPDATE documents SET blob_name = :n, size_bytes = :s WHERE id = :id"),
                {"n": name, "s": len(data), "id": r.id},
            )
            moved += 1
        conn.execute(text("ALTER TABLE documents DROP COLUMN content_markdown"))
    log("documents.migrated_to_blob", count=moved, container=blob.container_name)
    return moved
