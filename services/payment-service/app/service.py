from fastapi import HTTPException
from insurance_common.audit import audit
from insurance_common.auth import Principal
from insurance_common.timeutil import as_utc
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Payment

SERVICE_NAME = "payment-service"


def pay(db: Session, bus, policies, provider, p: Principal, body, idempotency_key: str, rid=None):
    """Returns (payment, created)."""
    existing = db.scalar(
        select(Payment).where(Payment.customer_user_id == p.sub, Payment.idempotency_key == idempotency_key)
    )
    if existing:
        if existing.policy_id != body.policy_id:
            raise HTTPException(409, "Idempotency-Key was already used for a different request (BR-PAY2)")
        return existing, False

    policy = policies.get(body.policy_id, request_id=rid)
    if policy is None or policy["customer_user_id"] != p.sub:
        raise HTTPException(404, "Policy not found")
    if policy["status"] != "APPROVED":
        raise HTTPException(409, f"Policy is {policy['status']}; only APPROVED policies can be paid (BR-PAY3)")
    already = db.scalar(select(Payment).where(Payment.policy_id == body.policy_id, Payment.status == "SUCCEEDED"))
    if already:
        raise HTTPException(409, "The first premium for this policy has already been paid (BR-PAY3)")

    amount = policy["annual_premium"]  # BR-PAY1: server-side amount
    result = provider.charge(amount=amount, currency="INR", token=body.payment_token, reference=policy["id"])
    payment = Payment(
        idempotency_key=idempotency_key,
        customer_user_id=p.sub,
        policy_id=policy["id"],
        policy_number=policy["policy_number"],
        amount=amount,
        currency="INR",
        method=body.method,
        status="SUCCEEDED" if result.success else "FAILED",
        provider_ref=result.provider_ref,
        failure_reason=result.failure_reason,
    )
    db.add(payment)
    db.commit()
    audit(
        "payment.charge",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"payment:{payment.id}",
        outcome="SUCCESS" if result.success else "FAILURE",
        request_id=rid,
        policy_id=policy["id"],
        amount=amount,
        method=body.method,
    )
    data = {
        "payment_id": payment.id,
        "policy_id": payment.policy_id,
        "policy_number": payment.policy_number,
        "customer_user_id": payment.customer_user_id,
        "customer_email": policy.get("customer_email"),
        "customer_name": policy.get("customer_name"),
        "product_code": policy.get("product_code"),
        "amount": payment.amount,
        "currency": payment.currency,
        "method": payment.method,
        "provider_ref": payment.provider_ref,
        "failure_reason": payment.failure_reason,
        "paid_at": as_utc(payment.created_at).isoformat(),
    }
    bus.publish("payment.succeeded" if result.success else "payment.failed", data, correlation_id=rid)
    return payment, True
