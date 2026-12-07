"""Business rules for quotes and the policy lifecycle."""

import os
import uuid
from datetime import date, timedelta

from fastapi import HTTPException
from insurance_common.audit import audit
from insurance_common.auth import Principal
from insurance_common.timeutil import as_utc, business_today, money, utcnow
from sqlalchemy.orm import Session

from .models import Policy, PolicyStatusHistory, Quote

SERVICE_NAME = "policy-service"

# Allowed transitions (docs/02-domain-context.md §5)
TRANSITIONS = {
    None: {"PENDING_REVIEW"},
    "PENDING_REVIEW": {"APPROVED", "REJECTED"},
    "APPROVED": {"ACTIVE"},
    "REJECTED": set(),
    "ACTIVE": set(),
}
EVENT_FOR_STATUS = {
    "PENDING_REVIEW": "policy.submitted",
    "APPROVED": "policy.approved",
    "REJECTED": "policy.rejected",
    "ACTIVE": "policy.activated",
}


def quote_validity() -> timedelta:
    return timedelta(days=int(os.getenv("QUOTE_VALIDITY_DAYS", "30")))


def quote_status(q: Quote) -> str:
    if q.converted:
        return "CONVERTED"
    if as_utc(q.valid_until) < utcnow():
        return "EXPIRED"
    return "ACTIVE"


def quote_out(q: Quote) -> dict:
    data = {c.name: getattr(q, c.name) for c in Quote.__table__.columns}
    data["status"] = quote_status(q)
    return data


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + years, day=28)


def policy_event_data(p: Policy) -> dict:
    return {
        "policy_id": p.id,
        "policy_number": p.policy_number,
        "quote_id": p.quote_id,
        "customer_user_id": p.customer_user_id,
        "customer_email": p.customer_email,
        "customer_name": p.customer_name,
        "product_code": p.product_code,
        "sum_insured": p.sum_insured,
        "term_years": p.term_years,
        "annual_premium": p.annual_premium,
        "status": p.status,
        "nominee_name": p.nominee_name,
        "decided_by": p.decided_by,
        "reason": p.decision_reason,
        "start_date": p.start_date.isoformat() if p.start_date else None,
        "end_date": p.end_date.isoformat() if p.end_date else None,
        "activated_at": p.activated_at.isoformat() if p.activated_at else None,
    }


def transition(
    db: Session, bus, policy: Policy, to_status: str, *, actor: str, reason: str | None = None, rid: str | None = None
) -> Policy:
    from_status = None if policy.status is None else policy.status
    if to_status not in TRANSITIONS[from_status]:
        raise HTTPException(409, f"Policy is {from_status}; cannot move to {to_status}")
    policy.status = to_status
    db.add(
        PolicyStatusHistory(
            policy_id=policy.id, from_status=from_status, to_status=to_status, actor=actor, reason=reason
        )
    )
    db.commit()
    audit(
        "policy.transition",
        service=SERVICE_NAME,
        actor=actor,
        resource=f"policy:{policy.id}",
        request_id=rid,
        from_status=from_status,
        to_status=to_status,
    )
    bus.publish(EVENT_FOR_STATUS[to_status], policy_event_data(policy), correlation_id=rid)
    return policy


def create_quote(db: Session, bus, customers, premiums, p: Principal, body, rid=None) -> Quote:
    profile = customers.get_by_user(p.sub, request_id=rid)
    if profile is None:
        raise HTTPException(422, "Complete your customer profile before requesting a quote (BR-Q4)")
    calc = premiums.calculate(
        {
            "product_code": body.product_code,
            "sum_insured": str(money(body.sum_insured)),
            "term_years": body.term_years,
            "age": profile["age"],
            "smoker": profile["smoker"],
            "occupation_class": profile["occupation_class"],
        },
        request_id=rid,
    )
    q = Quote(
        customer_user_id=p.sub,
        customer_id=profile["id"],
        customer_name=profile["full_name"],
        customer_email=profile["email"],
        product_code=body.product_code,
        sum_insured=str(money(body.sum_insured)),
        term_years=body.term_years,
        age_at_quote=profile["age"],
        smoker=profile["smoker"],
        occupation_class=profile["occupation_class"],
        breakdown=calc["breakdown"],
        total_premium=calc["total_premium"],
        rule_version=calc["rule_version"],
        calculation_id=calc["calculation_id"],
        valid_until=utcnow() + quote_validity(),
    )
    db.add(q)
    db.commit()
    audit("quote.create", service=SERVICE_NAME, actor=p.sub, role=p.role, resource=f"quote:{q.id}", request_id=rid)
    bus.publish(
        "quote.created",
        {
            "quote_id": q.id,
            "customer_user_id": q.customer_user_id,
            "customer_email": q.customer_email,
            "customer_name": q.customer_name,
            "product_code": q.product_code,
            "sum_insured": q.sum_insured,
            "term_years": q.term_years,
            "age_at_quote": q.age_at_quote,
            "breakdown": q.breakdown,
            "total_premium": q.total_premium,
            "rule_version": q.rule_version,
            "valid_until": as_utc(q.valid_until).isoformat(),
        },
        correlation_id=rid,
    )
    return q


KYC_MESSAGES = {
    "NOT_STARTED": "Complete KYC (PAN card + one ID proof) in your profile before applying (BR-K1)",
    "PENDING": "Your KYC is still being checked. You can apply once it is verified (BR-K1)",
    "REJECTED": "Your KYC was not verified. Upload the document again from your profile (BR-K1)",
}


def apply(db: Session, bus, customers, p: Principal, body, rid=None) -> Policy:
    if not body.declarations_accepted:
        raise HTTPException(422, "Declarations must be accepted (BR-P1)")
    profile = customers.get_by_user(p.sub, request_id=rid)
    kyc = (profile or {}).get("kyc_status", "NOT_STARTED")
    if kyc != "VERIFIED":
        raise HTTPException(409, KYC_MESSAGES.get(kyc, KYC_MESSAGES["NOT_STARTED"]))
    q = db.get(Quote, body.quote_id)
    if q is None or q.customer_user_id != p.sub:
        raise HTTPException(404, "Quote not found")
    status = quote_status(q)
    if status != "ACTIVE":
        raise HTTPException(409, f"Quote is {status} (BR-P1)")
    q.converted = True
    policy = Policy(
        id=uuid.uuid4().hex,
        policy_number=f"POL-{business_today().year}-{uuid.uuid4().hex[:8].upper()}",
        quote_id=q.id,
        customer_user_id=q.customer_user_id,
        customer_id=q.customer_id,
        customer_name=q.customer_name,
        customer_email=q.customer_email,
        product_code=q.product_code,
        sum_insured=q.sum_insured,
        term_years=q.term_years,
        annual_premium=q.total_premium,
        status=None,
        nominee_name=body.nominee_name.strip(),
        nominee_relationship=body.nominee_relationship,
    )
    db.add(policy)  # status is set by transition() before the commit
    return transition(db, bus, policy, "PENDING_REVIEW", actor=p.sub, rid=rid)


def decide(db: Session, bus, policy: Policy, body, rid=None) -> Policy:
    if body.decision == "REJECT" and len((body.reason or "").strip()) < 10:
        raise HTTPException(422, "A rejection reason of at least 10 characters is required (BR-P3)")
    if policy.status != "PENDING_REVIEW":
        raise HTTPException(409, f"Policy is {policy.status}; only PENDING_REVIEW can be decided (BR-P3)")
    policy.decided_at = utcnow()
    policy.decided_by = body.decided_by
    policy.decision_reason = (body.reason or "").strip() or None
    to_status = "APPROVED" if body.decision == "APPROVE" else "REJECTED"
    return transition(db, bus, policy, to_status, actor=body.decided_by, reason=policy.decision_reason, rid=rid)


def activate_from_payment(db: Session, bus, event) -> None:
    data = event.data
    policy = db.get(Policy, data["policy_id"])
    if policy is None or policy.status != "APPROVED":  # idempotent: duplicates and unknown ids are ignored
        return
    start = business_today()
    policy.start_date = start
    policy.end_date = add_years(start, policy.term_years) - timedelta(days=1)
    policy.activated_at = utcnow()
    policy.payment_id = data["payment_id"]
    transition(
        db,
        bus,
        policy,
        "ACTIVE",
        actor="payment-service",
        reason=f"payment {data['payment_id']}",
        rid=event.correlation_id,
    )
