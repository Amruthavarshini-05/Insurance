"""Render → guard → Azure Blob → chunk → embed → store. Idempotent per source event."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from insurance_common.audit import audit, log
from insurance_common.timeutil import utcnow
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .chunking import chunk_document
from .doctypes import EVENT_TO_DOCTYPE, FREEFORM_TYPES, PRODUCT_NAMES, SCHEMA_VERSION, TEMPLATES
from .embeddings import Embedder
from .formatting import inr, pct, sanitize
from .guard import validate_document
from .models import Chunk, Document
from .storage import BlobStore

SERVICE_NAME = "document-service"
REPLACED_ON_NEW_VERSION = {"PRODUCT_TERMS", "POLICY_WORDING"}  # only the latest version is retrievable

# Output is Markdown, not HTML, so HTML autoescaping does not apply; free text is sanitised instead.
_env = Environment(  # nosec B701
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    undefined=StrictUndefined,
    autoescape=False,  # noqa: S701 - Markdown output; inputs are sanitised
    keep_trailing_newline=True,
    trim_blocks=True,
    lstrip_blocks=True,
)
_env.filters["inr"] = inr
_env.filters["pct"] = pct


@dataclass
class Deps:
    blob: BlobStore
    embedder: Embedder
    bus: Any = None


def tenant_id() -> str:
    return os.getenv("TENANT_ID", "acme-insurance")


def front_matter(metadata: dict) -> str:
    return f"---\n{yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True)}---\n"


def render(doc_type: str, metadata: dict, context: dict) -> str:
    return front_matter(metadata) + _env.get_template(TEMPLATES[doc_type]).render(meta=metadata, **context)


def render_freeform(metadata: dict, sections: list[tuple[str, str]]) -> str:
    body = "".join(f"\n## {name}\n{text}\n" for name, text in sections)
    return f"{front_matter(metadata)}# {metadata['title']}\n{body}"


def store_document(
    db: Session,
    deps: Deps,
    doc_type: str,
    *,
    subject_id: str,
    title: str,
    customer_user_id: str | None,
    product_code: str,
    policy_number: str | None,
    quote_id: str | None,
    context: dict | None = None,
    sections: list | None = None,
    source_event=None,
    source: dict | None = None,
    uploaded_by: str | None = None,
) -> Document:
    title = sanitize(title)
    if source_event is not None:
        existing = db.scalar(select(Document).where(Document.source_event_id == source_event.event_id))
        if existing:
            return existing  # AC-DOC-03 idempotency
    previous = db.scalars(
        select(Document).where(Document.doc_type == doc_type, Document.subject_id == subject_id)
    ).all()
    version = max((d.version for d in previous), default=0) + 1
    doc_id = uuid.uuid4().hex
    metadata = {
        "doc_id": doc_id,
        "doc_type": doc_type,
        "schema_version": SCHEMA_VERSION,
        "tenant_id": tenant_id(),
        "title": title,
        "language": "en-IN",
        "visibility": "PUBLIC" if customer_user_id is None else "PRIVATE",
        "customer_user_id": customer_user_id,
        "product_code": product_code,
        "policy_number": policy_number,
        "quote_id": quote_id,
        "version": version,
        "generated_at": utcnow().isoformat(),
        "source_event_id": source_event.event_id if source_event else None,
        "source_event_type": source_event.type if source_event else None,
    }
    if doc_type in FREEFORM_TYPES:
        metadata["source_file"] = source["filename"] if source else None
        markdown = render_freeform(metadata, sections or [])
    else:
        markdown = render(doc_type, metadata, sanitize(context or {}))
    validate_document(doc_type, metadata, markdown)  # raises → nothing stored

    chunks = chunk_document(metadata, markdown)
    vectors = deps.embedder.embed([c["text"] for c in chunks]) if chunks else []

    folder = "uploads" if doc_type in FREEFORM_TYPES else "generated"
    blob_name = f"{folder}/{doc_type.lower()}/{product_code.lower()}/{doc_id}.md"
    blob_meta = {"doc_id": doc_id, "doc_type": doc_type, "version": version, "visibility": metadata["visibility"]}
    deps.blob.put(blob_name, markdown.encode(), "text/markdown; charset=utf-8", blob_meta)
    source_blob = None
    if source:
        source_blob = f"uploads/originals/{doc_id}/{source['filename']}"
        deps.blob.put(source_blob, source["data"], source["content_type"], blob_meta)

    doc = Document(
        id=doc_id,
        doc_type=doc_type,
        subject_id=subject_id,
        customer_user_id=customer_user_id,
        visibility=metadata["visibility"],
        title=title,
        product_code=product_code,
        policy_number=policy_number,
        version=version,
        doc_metadata=metadata,
        blob_name=blob_name,
        source_blob_name=source_blob,
        source_file=source["filename"] if source else None,
        source_content_type=source["content_type"] if source else None,
        size_bytes=len(source["data"]) if source else len(markdown.encode()),
        source_event_id=metadata["source_event_id"],
        uploaded_by=uploaded_by,
    )
    for c, vec in zip(chunks, vectors, strict=True):
        doc.chunks.append(
            Chunk(
                seq=c["seq"],
                section=c["section"],
                text=c["text"],
                customer_user_id=customer_user_id,
                visibility=metadata["visibility"],
                doc_type=doc_type,
                product_code=product_code,
                policy_number=policy_number,
                embedding=vec,
                embedding_model=deps.embedder.name,
            )
        )
    old_blobs = []
    if doc_type in REPLACED_ON_NEW_VERSION:
        for d in previous:
            old_blobs += [b for b in (d.blob_name, d.source_blob_name) if b]
            db.delete(d)
    db.add(doc)
    db.commit()
    for b in old_blobs:
        deps.blob.delete(b)
    audit(
        "document.generate",
        service=SERVICE_NAME,
        actor=uploaded_by or "system",
        resource=f"document:{doc_id}",
        doc_type=doc_type,
        version=version,
        chunks=len(chunks),
        blob=blob_name,
    )
    if deps.bus is not None:
        deps.bus.publish(
            "document.indexed",
            {
                "document_id": doc_id,
                "doc_type": doc_type,
                "product_code": product_code,
                "version": version,
                "chunks": len(chunks),
                "embedding_model": deps.embedder.name,
            },
        )
    return doc


def product_name(code: str, catalog: dict | None = None) -> str:
    if catalog and code in catalog:
        return catalog[code]["name"]
    return PRODUCT_NAMES.get(code, code)


def handle_event(db: Session, deps: Deps, event, catalog_cache: dict) -> Document:
    doc_type = EVENT_TO_DOCTYPE[event.type]
    d = dict(event.data)
    d["product_name"] = product_name(d.get("product_code", ""), catalog_cache)
    d["generated_date"] = event.occurred_at[:10]
    if doc_type == "QUOTE":
        d["valid_until_date"] = d["valid_until"][:10]
        short = d["quote_id"][:8].upper()
        return store_document(
            db,
            deps,
            doc_type,
            subject_id=d["quote_id"],
            title=f"Quote Q-{short} - {d['product_name']}",
            customer_user_id=d["customer_user_id"],
            product_code=d["product_code"],
            policy_number=None,
            quote_id=d["quote_id"],
            context=d,
            source_event=event,
        )
    if doc_type == "CLAIM_DECISION":
        d["approved"] = event.type == "claim.approved"
        return store_document(
            db,
            deps,
            doc_type,
            subject_id=d["claim_id"],
            title=f"Claim Decision {d['claim_number']}",
            customer_user_id=d["customer_user_id"],
            product_code=d["product_code"],
            policy_number=d["policy_number"],
            quote_id=None,
            context=d,
            source_event=event,
        )
    titles = {
        "APPROVAL_NOTICE": "Approval Notice",
        "REJECTION_NOTICE": "Rejection Notice",
        "PAYMENT_RECEIPT": "Payment Receipt",
        "POLICY_SCHEDULE": "Policy Schedule",
    }
    subject = d["payment_id"] if doc_type == "PAYMENT_RECEIPT" else d["policy_id"]
    return store_document(
        db,
        deps,
        doc_type,
        subject_id=subject,
        title=f"{titles[doc_type]} {d['policy_number']}",
        customer_user_id=d["customer_user_id"],
        product_code=d["product_code"],
        policy_number=d["policy_number"],
        quote_id=d.get("quote_id"),
        context=d,
        source_event=event,
    )


def refresh_product_terms(db: Session, deps: Deps, products: list[dict]) -> int:
    for product in products:
        store_document(
            db,
            deps,
            "PRODUCT_TERMS",
            subject_id=product["product_code"],
            title=f"Product Terms - {product['name']}",
            customer_user_id=None,
            product_code=product["product_code"],
            policy_number=None,
            quote_id=None,
            context={"product": product},
        )
    log("product_terms.refreshed", count=len(products))
    return len(products)


def reindex_stale(db: Session, embedder: Embedder, batch_size: int = 64) -> int:
    """Embed chunks that have no vector or a vector from a different model (after switching EMBEDDINGS)."""
    done = 0
    while True:
        rows = db.scalars(
            select(Chunk)
            .where(or_(Chunk.embedding.is_(None), Chunk.embedding_model != embedder.name))
            .limit(batch_size)
        ).all()
        if not rows:
            break
        for chunk, vec in zip(rows, embedder.embed([c.text for c in rows]), strict=True):
            chunk.embedding, chunk.embedding_model = vec, embedder.name
        db.commit()
        done += len(rows)
    if done:
        log("chunks.reindexed", count=done, model=embedder.name)
    return done
