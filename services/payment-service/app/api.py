from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from insurance_common.app import request_id
from insurance_common.auth import ADMIN, CUSTOMER, SERVICE, UNDERWRITER, Principal, get_principal, require_roles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import service
from .models import Payment
from .schemas import PaymentOut, PaymentRequest

STAFF = {ADMIN, UNDERWRITER, SERVICE}


def build_router(database, bus, policies, provider) -> APIRouter:
    router = APIRouter(tags=["payments"])
    get_db = database.dependency

    @router.post("/payments", status_code=201, response_model=PaymentOut)
    def pay(
        body: PaymentRequest,
        request: Request,
        response: Response,
        idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=64),
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        payment, created = service.pay(db, bus, policies, provider, p, body, idempotency_key, rid=request_id(request))
        if not created:
            response.status_code = 200
        return payment

    @router.get("/payments", response_model=list[PaymentOut])
    def list_payments(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        stmt = select(Payment).order_by(Payment.created_at.desc()).limit(200)
        if p.role not in STAFF:
            stmt = stmt.where(Payment.customer_user_id == p.sub)
        return db.scalars(stmt).all()

    @router.get("/payments/{payment_id}", response_model=PaymentOut)
    def get_payment(payment_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        payment = db.get(Payment, payment_id)
        if payment is None or (p.role not in STAFF and payment.customer_user_id != p.sub):
            raise HTTPException(404, "Payment not found")
        return payment

    return router
