"""Claims workflow: filing (BR-CL1..3), uploads + AI validation (BR-CL4, BR-CL5), human decision (BR-CL6)."""

from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from insurance_common.access import authorize, underwriter_claim_limit
from insurance_common.audit import audit, log
from insurance_common.auth import UNDERWRITER, Principal
from insurance_common.timeutil import as_utc, business_today, inr, money, utcnow
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Claim, ClaimDocument, ClaimHistory
from .reading import ALLOWED, FileRejected, read_document
from .requirements import CLAIM_TYPES, DOC_SPECS, documents_for
from .validation import ClaimContext, assess_claim, validate_document

SERVICE_NAME = "claims-service"
OPEN = {"DRAFT", "AI_REVIEW", "ACTION_REQUIRED", "PENDING_APPROVAL"}
EDITABLE = {"DRAFT", "ACTION_REQUIRED"}
STATUS_MESSAGES = {
    "DRAFT": "Upload the documents below, then submit your claim.",
    "AI_REVIEW": "We're checking your documents. This usually takes a minute.",
    "ACTION_REQUIRED": "Some documents need your attention. Fix them and submit again.",
    "PENDING_APPROVAL": "Your documents are checked. A claims officer is reviewing your claim.",
    "APPROVED": "Your claim is approved.",
    "REJECTED": "Your claim was not approved.",
}


def iso(value):
    value = as_utc(value) if value is not None and hasattr(value, "tzinfo") else value
    return value.isoformat() if value is not None else None


def money_str(value) -> str:
    return f"{money(value):.2f}"


# ---------- views ----------
def current_documents(db: Session, claim_id: str) -> list[ClaimDocument]:
    return list(
        db.scalars(
            select(ClaimDocument)
            .where(ClaimDocument.claim_id == claim_id, ClaimDocument.superseded.is_(False))
            .order_by(ClaimDocument.uploaded_at)
        )
    )


def document_view(d: ClaimDocument) -> dict:
    return {
        "id": d.id,
        "doc_type": d.doc_type,
        "label": DOC_SPECS[d.doc_type]["label"],
        "filename": d.filename,
        "size_bytes": d.size_bytes,
        "uploaded_at": iso(d.uploaded_at),
        "validation_status": d.validation_status,
        "validation_message": d.validation_message,
        "checks": d.checks or [],
    }


def review_document_view(d: ClaimDocument) -> dict:
    return {
        **document_view(d),
        "detected_type": d.detected_type,
        "extracted": d.extracted or {},
        "ai_notes": d.ai_notes or [],
        "read_method": d.read_method,
    }


def summary_view(c: Claim) -> dict:
    return {
        "id": c.id,
        "claim_number": c.claim_number,
        "policy_number": c.policy_number,
        "product_code": c.product_code,
        "claim_type": c.claim_type,
        "claimed_amount": c.claimed_amount,
        "status": c.status,
        "customer_name": c.customer_name,
        "created_at": iso(c.created_at),
        "submitted_at": iso(c.submitted_at),
    }


def claim_view(db: Session, c: Claim) -> dict:
    """Customer view: no AI recommendation, risk flags or suggested amount (BR-CL7)."""
    docs = {d.doc_type: d for d in current_documents(db, c.id)}
    checklist = [
        {**item, "document": document_view(docs[item["doc_type"]]) if item["doc_type"] in docs else None}
        for item in documents_for(c.claim_type)
    ]
    message = STATUS_MESSAGES[c.status]
    if c.status == "APPROVED" and c.approved_amount:
        message = f"Your claim is approved for {inr(Decimal(c.approved_amount))}."
    return {
        **summary_view(c),
        "policy_id": c.policy_id,
        "claim_type_label": CLAIM_TYPES[c.claim_type]["label"],
        "incident_date": c.incident_date.isoformat(),
        "description": c.description,
        "status_message": message,
        "action_message": c.action_message if c.status == "ACTION_REQUIRED" else None,
        "approved_amount": c.approved_amount,
        "decision_reason": c.decision_reason if c.decided_at else None,
        "decided_at": iso(c.decided_at),
        "sum_insured": c.sum_insured,
        "available_cover": money_str(available_cover(db, c.policy_id, c.sum_insured, c.id)),
        "checklist": checklist,
    }


def review_view(db: Session, c: Claim) -> dict:
    ai = None
    if c.ai_reviewed_at is not None:
        ai = {
            "recommendation": c.ai_recommendation,
            "summary": c.ai_summary or "",
            "risk_flags": c.ai_risk_flags or [],
            "suggested_amount": c.ai_suggested_amount,
            "reviewed_at": iso(c.ai_reviewed_at),
            "model": c.ai_model,
        }
    history = db.scalars(select(ClaimHistory).where(ClaimHistory.claim_id == c.id).order_by(ClaimHistory.id))
    return {
        **claim_view(db, c),
        "customer_user_id": c.customer_user_id,
        "approved_so_far": money_str(approved_so_far(db, c.policy_id, c.id)),
        "policy_start": c.policy_start.isoformat(),
        "policy_end": c.policy_end.isoformat(),
        "nominee_name": c.nominee_name,
        "ai": ai,
        "documents": [review_document_view(d) for d in current_documents(db, c.id)],
        "history": [
            {"from_status": h.from_status, "to_status": h.to_status, "actor": h.actor, "note": h.note, "at": iso(h.at)}
            for h in history
        ],
        "decided_by": c.decided_by,
        "ai_recommendation_at_decision": c.ai_recommendation_at_decision,
    }


# ---------- helpers ----------
def approved_so_far(db: Session, policy_id: str, exclude_claim_id: str | None = None) -> Decimal:
    rows = db.scalars(
        select(Claim.approved_amount).where(
            Claim.policy_id == policy_id, Claim.status == "APPROVED", Claim.id != (exclude_claim_id or "")
        )
    ).all()
    return sum((Decimal(r) for r in rows if r), Decimal("0"))


def available_cover(db: Session, policy_id: str, sum_insured, exclude_claim_id: str | None = None) -> Decimal:
    """BR-CL11: sum insured minus what has already been approved on this policy."""
    return max(money(sum_insured) - approved_so_far(db, policy_id, exclude_claim_id), Decimal("0"))


def context(c: Claim, db: Session | None = None) -> ClaimContext:
    return ClaimContext(
        c.claim_type,
        c.customer_name,
        c.nominee_name,
        c.policy_start,
        c.policy_end,
        c.incident_date,
        Decimal(c.claimed_amount),
        Decimal(c.sum_insured),
        available_cover(db, c.policy_id, c.sum_insured, c.id) if db is not None else None,
    )


def transition(db: Session, c: Claim, to: str, actor: str, note: str | None = None) -> None:
    db.add(ClaimHistory(claim_id=c.id, from_status=c.status if c.id else None, to_status=to, actor=actor, note=note))
    c.status = to


def event_data(c: Claim, message: str | None = None) -> dict:
    return {
        "claim_id": c.id,
        "claim_number": c.claim_number,
        "policy_id": c.policy_id,
        "policy_number": c.policy_number,
        "product_code": c.product_code,
        "claim_type": c.claim_type,
        "claim_type_label": CLAIM_TYPES[c.claim_type]["label"],
        "customer_user_id": c.customer_user_id,
        "customer_email": c.customer_email,
        "customer_name": c.customer_name,
        "claimed_amount": c.claimed_amount,
        "approved_amount": c.approved_amount,
        "reason": c.decision_reason,
        "message": message,
    }


def load_claim(db: Session, claim_id: str, p: Principal, action: str = "read") -> Claim:
    """Record access by role (docs/02 §4f): someone else's claim is 404, a forbidden action is 403."""
    c = db.get(Claim, claim_id)
    if c is None:
        raise HTTPException(404, "Claim not found")
    authorize(p, "claim", action, owner_id=c.customer_user_id, not_found="Claim not found")
    return c


def parse_money(value, field: str) -> Decimal:
    try:
        amount = money(value)
    except (InvalidOperation, ValueError, TypeError):
        raise HTTPException(422, f"{field} must be a number") from None
    if amount <= 0:
        raise HTTPException(422, f"{field} must be greater than 0")
    return amount


# ---------- filing ----------
def file_claim(db: Session, policies, p: Principal, body, rid=None) -> Claim:
    policy = policies.get(body.policy_id, request_id=rid)
    if policy is None or policy["customer_user_id"] != p.sub:
        raise HTTPException(404, "Policy not found")
    if policy["status"] != "ACTIVE":
        raise HTTPException(409, f"Policy is {policy['status']}; claims can only be filed on ACTIVE policies (BR-CL1)")
    spec = CLAIM_TYPES[body.claim_type]
    if spec["product_code"] != policy["product_code"]:
        raise HTTPException(422, f"A {spec['label'].lower()} claim doesn't apply to a {policy['product_code']} policy")
    start, end = date.fromisoformat(policy["start_date"]), date.fromisoformat(policy["end_date"])
    if body.incident_date > business_today():
        raise HTTPException(422, "The incident date can't be in the future (BR-CL1)")
    if not start <= body.incident_date <= end:
        raise HTTPException(422, f"The incident date must be inside the policy period {start} to {end} (BR-CL1)")
    amount = parse_money(body.claimed_amount, "claimed_amount")
    sum_insured = money(policy["sum_insured"])
    if amount > sum_insured:
        raise HTTPException(
            422,
            f"Your policy covers up to {inr(sum_insured)}, so you can't claim {inr(amount)}. "
            f"Enter {inr(sum_insured)} or less (BR-CL2)",
        )
    available = available_cover(db, policy["id"], sum_insured)
    if amount > available:
        raise HTTPException(
            422,
            f"{inr(sum_insured - available)} has already been paid on this policy, so "
            f"{inr(available)} of your {inr(sum_insured)} cover is left. You can claim up to "
            f"{inr(available)} (BR-CL11)",
        )
    open_claim = db.scalar(select(Claim).where(Claim.policy_id == policy["id"], Claim.status.in_(OPEN)))
    if open_claim:
        raise HTTPException(409, f"Claim {open_claim.claim_number} on this policy is still open (BR-CL3)")

    c = Claim(
        policy_id=policy["id"],
        policy_number=policy["policy_number"],
        product_code=policy["product_code"],
        sum_insured=money_str(sum_insured),
        policy_start=start,
        policy_end=end,
        nominee_name=policy.get("nominee_name") or "",
        customer_user_id=p.sub,
        customer_name=policy.get("customer_name") or "",
        customer_email=policy.get("customer_email") or p.email,
        claim_type=body.claim_type,
        incident_date=body.incident_date,
        claimed_amount=money_str(amount),
        description=body.description.strip(),
        status="DRAFT",
    )
    db.add(c)
    db.flush()
    db.add(ClaimHistory(claim_id=c.id, from_status=None, to_status="DRAFT", actor=p.sub, note="Claim started"))
    db.commit()
    audit(
        "claim.file",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"claim:{c.id}",
        outcome="SUCCESS",
        request_id=rid,
        policy_id=c.policy_id,
        claim_type=c.claim_type,
        amount=c.claimed_amount,
    )
    return c


# ---------- documents ----------
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def upload_document(
    db: Session, blobs, llm, p: Principal, claim_id: str, doc_type: str, filename: str, data: bytes, rid=None
) -> ClaimDocument:
    c = load_claim(db, claim_id, p, "upload")
    if c.status not in EDITABLE:
        raise HTTPException(409, f"Claim is {c.status}; documents can't be changed now")
    allowed = {d["doc_type"] for d in documents_for(c.claim_type)}
    if doc_type not in allowed:
        raise HTTPException(422, f"{doc_type} isn't needed for a {CLAIM_TYPES[c.claim_type]['label'].lower()} claim")
    filename = SAFE_NAME.sub("_", (filename or "upload").rsplit("/", 1)[-1].rsplit("\\", 1)[-1])[-120:] or "upload"
    try:
        text, method = read_document(filename, data)
    except FileRejected as exc:
        raise HTTPException(422, str(exc)) from None
    ext = "." + filename.rsplit(".", 1)[-1].lower()

    doc = ClaimDocument(
        claim_id=c.id,
        doc_type=doc_type,
        filename=filename,
        content_type=ALLOWED[ext],
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        blob_name="",
        read_method=method,
        text_excerpt=text[:4000],
    )
    db.add(doc)
    db.flush()
    doc.blob_name = f"claims/{c.claim_number}/{doc_type}/{doc.id}-{filename}"
    blobs.put(doc.blob_name, data, ALLOWED[ext], {"claim_id": c.id, "doc_type": doc_type, "sha256": doc.sha256})
    c.ai_model = apply_result(doc, validate_document(llm, doc_type, text, method, context(c, db))) or c.ai_model
    for old in db.scalars(
        select(ClaimDocument).where(
            ClaimDocument.claim_id == c.id,
            ClaimDocument.doc_type == doc_type,
            ClaimDocument.id != doc.id,
            ClaimDocument.superseded.is_(False),
        )
    ):
        old.superseded = True  # BR-CL4: the newer upload replaces it (the blob is kept for the audit trail)
    db.commit()
    audit(
        "claim.document.upload",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"claim:{c.id}",
        outcome="SUCCESS",
        request_id=rid,
        doc_type=doc_type,
        validation=doc.validation_status,
        read_method=method,
        size=len(data),
    )
    return doc


def apply_result(doc: ClaimDocument, result) -> str | None:
    doc.validation_status = result.status
    doc.validation_message = result.message
    doc.checks = result.checks
    doc.detected_type = result.detected_type
    doc.extracted = result.extracted
    doc.ai_notes = result.ai_notes
    return result.model


def download(db: Session, blobs, p: Principal, claim_id: str, document_id: str) -> tuple[ClaimDocument, bytes]:
    c = load_claim(db, claim_id, p, "download")
    doc = db.get(ClaimDocument, document_id)
    if doc is None or doc.claim_id != c.id:
        raise HTTPException(404, "Document not found")
    try:
        return doc, blobs.get(doc.blob_name)
    except FileNotFoundError:
        raise HTTPException(404, "Document file not found") from None


# ---------- submit + AI review ----------
def submit(db: Session, bus, p: Principal, claim_id: str, rid=None) -> Claim:
    c = load_claim(db, claim_id, p, "submit")
    if c.status not in EDITABLE:
        raise HTTPException(409, f"Claim is already {c.status}")
    docs = {d.doc_type: d for d in current_documents(db, c.id)}
    todo = []
    for doc_type in CLAIM_TYPES[c.claim_type]["required"]:
        label = DOC_SPECS[doc_type]["label"]
        if doc_type not in docs:
            todo.append(f"{label} (missing)")
        elif docs[doc_type].validation_status == "INVALID":
            todo.append(f"{label} ({docs[doc_type].validation_message})")
    if todo:
        raise HTTPException(409, "Upload or fix before submitting: " + "; ".join(todo))
    transition(db, c, "AI_REVIEW", p.sub, "Submitted by customer")
    c.submitted_at = utcnow()
    c.action_message = None
    db.commit()
    audit(
        "claim.submit",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"claim:{c.id}",
        outcome="SUCCESS",
        request_id=rid,
    )
    bus.publish("claim.submitted", event_data(c), correlation_id=rid)
    return c


def run_review(
    database, bus, blobs, llm, claim_id: str, actor: str = "ai-review", revalidate: bool = False, rid=None
) -> None:
    """Background: re-check what needs it, assess the claim, move it to PENDING_APPROVAL or ACTION_REQUIRED."""
    with database.session() as db:
        c = db.get(Claim, claim_id)
        if c is None or c.status != "AI_REVIEW":
            return
        try:
            ctx = context(c, db)
            docs = current_documents(db, c.id)
            model = None
            for doc in docs:
                if revalidate or doc.validation_status == "UNVERIFIED":
                    text, method = doc.text_excerpt, doc.read_method
                    if revalidate or method == "none":
                        try:
                            text, method = read_document(doc.filename, blobs.get(doc.blob_name))
                            doc.read_method, doc.text_excerpt = method, text[:4000]
                        except (FileNotFoundError, FileRejected):
                            pass
                    model = apply_result(doc, validate_document(llm, doc.doc_type, text, method, ctx)) or model
            hashes = [d.sha256 for d in docs]
            dup_rows = db.scalars(
                select(Claim.claim_number)
                .join(ClaimDocument, Claim.id == ClaimDocument.claim_id)
                .where(ClaimDocument.claim_id != c.id, ClaimDocument.sha256.in_(hashes))
            ).all()
            duplicates = sorted(set(dup_rows))
            if len(hashes) != len(set(hashes)):
                duplicates.append(f"{c.claim_number} (same file uploaded as two different documents)")
            since = c.incident_date - timedelta(days=90)
            previous = len(
                db.scalars(
                    select(Claim.id).where(
                        Claim.policy_id == c.policy_id, Claim.id != c.id, Claim.incident_date >= since
                    )
                ).all()
            )
            views = [{**review_document_view(d)} for d in docs]
            result = assess_claim(
                ctx, views, CLAIM_TYPES[c.claim_type]["required"], duplicates=duplicates, previous_claims=previous
            )
            c.ai_recommendation, c.ai_summary = result.recommendation, result.summary
            c.ai_risk_flags, c.ai_suggested_amount = result.risk_flags, money_str(result.suggested_amount)
            c.ai_reviewed_at = utcnow()
            c.ai_model = model or c.ai_model
            if result.action_message:
                c.action_message = result.action_message
                transition(db, c, "ACTION_REQUIRED", actor, result.action_message)
                event = "claim.action_required"
            else:
                transition(db, c, "PENDING_APPROVAL", actor, f"AI recommendation: {result.recommendation}")
                event = "claim.ready_for_review"
            db.commit()
            audit(
                "claim.ai_review",
                service=SERVICE_NAME,
                actor=actor,
                role="SERVICE",
                resource=f"claim:{c.id}",
                outcome="SUCCESS",
                request_id=rid,
                result=c.status,
                recommendation=result.recommendation,
                flags=[f["code"] for f in result.risk_flags],
            )
            bus.publish(event, event_data(c, c.action_message), correlation_id=rid)
        except Exception as exc:  # noqa: BLE001 - never leave a claim stuck in AI_REVIEW
            db.rollback()
            c = db.get(Claim, claim_id)
            log("claim.ai_review.error", claim_id=claim_id, error=type(exc).__name__)
            c.ai_recommendation, c.ai_summary = "REVIEW_CAREFULLY", "AI review failed; check every document by hand."
            c.ai_risk_flags = [{"code": "UNVERIFIED_DOCUMENTS", "detail": "AI review failed; check by hand"}]
            c.ai_suggested_amount, c.ai_reviewed_at = c.claimed_amount, utcnow()
            transition(db, c, "PENDING_APPROVAL", actor, "AI review failed; sent to a claims officer")
            db.commit()
            bus.publish("claim.ready_for_review", event_data(c), correlation_id=rid)


# ---------- staff ----------
def decide(db: Session, bus, p: Principal, claim_id: str, body, rid=None) -> Claim:
    c = load_claim(db, claim_id, p, "decide")
    if c.status != "PENDING_APPROVAL":
        raise HTTPException(409, f"Only claims waiting for approval can be decided; this one is {c.status}")
    reason = (body.reason or "").strip()
    if body.decision in ("REJECT", "REQUEST_DOCUMENTS") and len(reason) < 10:
        raise HTTPException(422, "Give a reason of at least 10 characters (BR-CL6)")
    if body.decision == "REQUEST_DOCUMENTS":
        c.action_message = reason
        transition(db, c, "ACTION_REQUIRED", p.sub, reason)
        db.commit()
        audit(
            "claim.request_documents",
            service=SERVICE_NAME,
            actor=p.sub,
            role=p.role,
            resource=f"claim:{c.id}",
            outcome="SUCCESS",
            request_id=rid,
        )
        bus.publish("claim.action_required", event_data(c, reason), correlation_id=rid)
        return c
    if body.decision == "APPROVE":
        if body.approved_amount is None:
            raise HTTPException(422, "approved_amount is required to approve")
        amount = parse_money(body.approved_amount, "approved_amount")
        available = available_cover(db, c.policy_id, c.sum_insured, c.id)
        limit = min(Decimal(c.claimed_amount), available)
        if amount > limit:
            why = "the claimed amount" if limit == Decimal(c.claimed_amount) else "the cover left on the policy"
            raise HTTPException(422, f"You can approve at most {inr(limit)} ({why}; BR-CL6, BR-CL11)")
        if p.role == UNDERWRITER and amount > underwriter_claim_limit():
            raise HTTPException(403, f"Approvals above {inr(underwriter_claim_limit())} need an admin (BR-CL12)")
        c.approved_amount = money_str(amount)
        to, event = "APPROVED", "claim.approved"
    else:
        to, event = "REJECTED", "claim.rejected"
    c.decision, c.decision_reason = body.decision, reason or None
    c.decided_by, c.decided_at = p.sub, utcnow()
    c.ai_recommendation_at_decision = c.ai_recommendation
    c.action_message = None
    transition(db, c, to, p.sub, reason or None)
    db.commit()
    audit(
        f"claim.{body.decision.lower()}",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"claim:{c.id}",
        outcome="SUCCESS",
        request_id=rid,
        amount=c.approved_amount,
        ai_recommendation=c.ai_recommendation,
    )
    bus.publish(event, event_data(c), correlation_id=rid)
    return c


def start_revalidation(db: Session, p: Principal, claim_id: str, rid=None) -> Claim:
    c = load_claim(db, claim_id, p, "revalidate")
    if c.status not in {"PENDING_APPROVAL", "ACTION_REQUIRED"}:
        raise HTTPException(409, f"Claim is {c.status}; only claims waiting for approval or action can be re-checked")
    transition(db, c, "AI_REVIEW", p.sub, "Re-check requested by claims officer")
    db.commit()
    audit(
        "claim.revalidate",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"claim:{c.id}",
        outcome="SUCCESS",
        request_id=rid,
    )
    return c


def cover_for_policy(db: Session, policies, p: Principal, policy_id: str, rid=None) -> dict:
    policy = policies.get(policy_id, request_id=rid)
    if policy is None or (policy["customer_user_id"] != p.sub and not p.is_staff):
        raise HTTPException(404, "Policy not found")
    sum_insured = money(policy["sum_insured"])
    paid = approved_so_far(db, policy_id)
    open_claim = db.scalar(select(Claim).where(Claim.policy_id == policy_id, Claim.status.in_(OPEN)))
    return {
        "policy_id": policy_id,
        "sum_insured": money_str(sum_insured),
        "approved_so_far": money_str(paid),
        "available_cover": money_str(max(sum_insured - paid, Decimal("0"))),
        "open_claim_number": open_claim.claim_number if open_claim else None,
    }
