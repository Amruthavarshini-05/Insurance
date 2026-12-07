"""KYC workflow: upload + verify, status per customer, staff review (BR-K1..K9)."""

from __future__ import annotations

import re

from fastapi import HTTPException
from insurance_common.access import authorize
from insurance_common.audit import audit
from insurance_common.auth import Principal
from insurance_common.timeutil import as_utc, utcnow
from sqlalchemy import select
from sqlalchemy.orm import Session

from .kyc import KYC_TYPES, PAN_SLOT, PROOF_SLOT, SLOTS, Profile, verify
from .models import Customer, KycDocument
from .reading import ALLOWED, FileRejected, read_document

SERVICE_NAME = "customer-service"
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
STATUS_MESSAGES = {
    "NOT_STARTED": "Upload your PAN card and one identity/address proof to complete KYC.",
    "PENDING": "We're checking your documents. You can buy a policy once KYC is verified.",
    "VERIFIED": "KYC complete. You can buy policies.",
    "REJECTED": "A document couldn't be verified. See the reason below and upload it again.",
}


def iso(value):
    return as_utc(value).isoformat() if value is not None else None


def current(db: Session, customer_id: str) -> list[KycDocument]:
    return list(
        db.scalars(
            select(KycDocument)
            .where(KycDocument.customer_id == customer_id, KycDocument.superseded.is_(False))
            .order_by(KycDocument.uploaded_at)
        )
    )


def latest_by_slot(docs: list[KycDocument]) -> dict[str, KycDocument]:
    out: dict[str, KycDocument] = {}
    for d in docs:  # ordered by upload time: the last one per slot wins
        out[d.slot] = d
    return out


def recompute(customer: Customer, docs: list[KycDocument], reason: str | None = None) -> str:
    slots = latest_by_slot(docs)
    if not slots:
        status = "NOT_STARTED"
    elif all(slots.get(s) is not None and slots[s].status == "VERIFIED" for s in (PAN_SLOT, PROOF_SLOT)):
        status = "VERIFIED"
    elif any(d.status == "REJECTED" for d in slots.values()):
        status = "REJECTED"
    else:
        status = "PENDING"
    if status != customer.kyc_status or reason:
        customer.kyc_status = status
        customer.kyc_updated_at = utcnow()
    customer.kyc_message = reason or STATUS_MESSAGES[status]
    return status


# ---------- views
def document_view(d: KycDocument) -> dict:
    return {
        "id": d.id,
        "doc_type": d.doc_type,
        "label": KYC_TYPES[d.doc_type]["label"],
        "slot": d.slot,
        "filename": d.filename,
        "size_bytes": d.size_bytes,
        "uploaded_at": iso(d.uploaded_at),
        "status": d.status,
        "message": d.message,
        "checks": d.checks or [],
        "masked_number": d.masked_number,
    }


def review_document_view(d: KycDocument) -> dict:
    return {
        **document_view(d),
        "read_method": d.read_method,
        "extracted": d.extracted or {},
        "keywords_found": d.keywords_found or [],
        "flags": d.flags or [],
        "ai_notes": d.ai_notes or [],
        "ai_model": d.ai_model,
        "reviewed_by": d.reviewed_by,
        "reviewed_at": iso(d.reviewed_at),
        "review_reason": d.review_reason,
    }


def kyc_view(db: Session, c: Customer) -> dict:
    slots = latest_by_slot(current(db, c.id))
    return {
        "status": c.kyc_status,
        "message": c.kyc_message or STATUS_MESSAGES[c.kyc_status],
        "updated_at": iso(c.kyc_updated_at),
        "slots": [{**s, "document": document_view(slots[s["slot"]]) if s["slot"] in slots else None} for s in SLOTS],
    }


def case_summary(db: Session, c: Customer) -> dict:
    docs = current(db, c.id)
    return {
        "customer_id": c.id,
        "full_name": c.full_name,
        "email": c.email,
        "kyc_status": c.kyc_status,
        "needs_review": sum(1 for d in docs if d.status == "NEEDS_REVIEW"),
        "flags": sorted({f for d in docs for f in d.flags or []}),
        "updated_at": iso(c.kyc_updated_at),
    }


def case_view(db: Session, c: Customer) -> dict:
    return {
        **case_summary(db, c),
        "date_of_birth": c.date_of_birth.isoformat(),
        "message": c.kyc_message,
        "documents": [review_document_view(d) for d in reversed(current(db, c.id))],
    }


# ---------- customer actions
def upload(
    db: Session, blobs, llm, bus, p: Principal, customer: Customer, doc_type: str, filename: str, data: bytes, rid=None
) -> KycDocument:
    authorize(p, "kyc", "upload", owner_id=customer.user_id, not_found="Profile not found")
    if doc_type not in KYC_TYPES:
        raise HTTPException(422, "doc_type must be one of: " + ", ".join(KYC_TYPES))
    filename = SAFE_NAME.sub("_", (filename or "upload").replace("\\", "/").rsplit("/", 1)[-1])[-120:] or "upload"
    try:
        text, method = read_document(filename, data)
    except FileRejected as exc:
        raise HTTPException(422, str(exc)) from None
    ext = "." + filename.rsplit(".", 1)[-1].lower()

    def duplicate_of(digest: str) -> bool:
        return (
            db.scalar(
                select(KycDocument.id)
                .where(
                    KycDocument.number_hash == digest,
                    KycDocument.customer_id != customer.id,
                    KycDocument.status != "REJECTED",
                )
                .limit(1)
            )
            is not None
        )

    result = verify(
        llm, doc_type, text, method, Profile(customer.id, customer.full_name, customer.date_of_birth), duplicate_of
    )
    doc = KycDocument(
        customer_id=customer.id,
        user_id=customer.user_id,
        doc_type=doc_type,
        slot=KYC_TYPES[doc_type]["slot"],
        filename=filename,
        content_type=ALLOWED[ext],
        size_bytes=len(data),
        blob_name="",
        read_method=method,
        status=result.status,
        message=result.message,
        checks=result.checks,
        masked_number=result.masked_number,
        number_hash=result.number_hash,
        extracted=result.extracted,
        keywords_found=result.keywords_found,
        flags=result.flags,
        ai_notes=result.ai_notes,
        ai_model=result.model,
    )
    db.add(doc)
    db.flush()
    doc.blob_name = f"kyc/{customer.id}/{doc_type}/{doc.id}-{filename}"
    blobs.put(doc.blob_name, data, ALLOWED[ext], {"customer_id": customer.id, "doc_type": doc_type})
    for old in current(db, customer.id):
        if old.slot == doc.slot and old.id != doc.id:
            old.superseded = True  # the newest upload for a slot replaces the earlier one
    before = customer.kyc_status
    status = recompute(customer, current(db, customer.id))
    db.commit()
    audit(
        "kyc.upload",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"customer:{customer.id}",
        outcome=result.status,
        request_id=rid,
        doc_type=doc_type,
        read_method=method,
        flags=result.flags,
    )
    publish_status(bus, customer, before, status, rid)
    if result.status == "NEEDS_REVIEW":
        bus.publish("kyc.needs_review", event_data(customer, doc), correlation_id=rid)
    return doc


def event_data(c: Customer, doc: KycDocument | None = None) -> dict:
    data = {
        "customer_id": c.id,
        "user_id": c.user_id,
        "customer_email": c.email,
        "customer_name": c.full_name,
        "kyc_status": c.kyc_status,
        "message": c.kyc_message,
    }
    if doc is not None:
        data |= {"doc_type": doc.doc_type, "document_message": doc.message}
    return data


def publish_status(bus, c: Customer, before: str, after: str, rid=None) -> None:
    if after != before and after in ("VERIFIED", "REJECTED"):
        bus.publish(f"kyc.{after.lower()}", event_data(c), correlation_id=rid)


def reset_after_name_change(db: Session, c: Customer) -> bool:
    """BR-K9: a VERIFIED KYC no longer matches a changed name."""
    docs = current(db, c.id)
    if not docs:
        return False
    for d in docs:
        d.superseded = True
    recompute(c, [], "Your name changed, so please upload your KYC documents again.")
    return True


def download(db: Session, blobs, p: Principal, customer: Customer, document_id: str) -> tuple[KycDocument, bytes]:
    authorize(p, "kyc", "download", owner_id=customer.user_id, not_found="Document not found")
    doc = db.get(KycDocument, document_id)
    if doc is None or doc.customer_id != customer.id:
        raise HTTPException(404, "Document not found")
    try:
        return doc, blobs.get(doc.blob_name)
    except FileNotFoundError:
        raise HTTPException(404, "Document file not found") from None


# ---------- staff
def decide(db: Session, bus, p: Principal, customer: Customer, document_id: str, body, rid=None) -> KycDocument:
    authorize(p, "kyc", "decide")
    doc = db.get(KycDocument, document_id)
    if doc is None or doc.customer_id != customer.id or doc.superseded:
        raise HTTPException(404, "Document not found")
    if doc.status != "NEEDS_REVIEW":
        raise HTTPException(409, f"Only documents waiting for review can be decided; this one is {doc.status}")
    reason = (body.reason or "").strip()
    if len(reason) < 10:
        raise HTTPException(422, "Give a reason of at least 10 characters (BR-K8)")
    doc.status = "VERIFIED" if body.decision == "APPROVE" else "REJECTED"
    doc.message = (
        f"{KYC_TYPES[doc.doc_type]['label']} verified by our team."
        if doc.status == "VERIFIED"
        else f"Not accepted: {reason}"
    )
    doc.reviewed_by, doc.reviewed_at, doc.review_reason = p.sub, utcnow(), reason
    before = customer.kyc_status
    after = recompute(customer, current(db, customer.id))
    db.commit()
    audit(
        f"kyc.{body.decision.lower()}",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"customer:{customer.id}",
        outcome="SUCCESS",
        request_id=rid,
        doc_type=doc.doc_type,
    )
    publish_status(bus, customer, before, after, rid)
    return doc
