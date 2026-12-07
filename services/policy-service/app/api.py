from fastapi import APIRouter, Depends, HTTPException, Query, Request
from insurance_common.app import request_id
from insurance_common.auth import ADMIN, CUSTOMER, SERVICE, UNDERWRITER, Principal, get_principal, require_roles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import service
from .models import Policy, PolicyStatusHistory, Quote
from .schemas import (
    ApplicationRequest,
    DecisionRequest,
    PolicyOut,
    PolicyStatus,
    QuoteOut,
    QuoteRequest,
    StatusChangeOut,
)

STAFF = {ADMIN, UNDERWRITER, SERVICE}


def build_router(database, bus, customers, premiums) -> APIRouter:
    router = APIRouter(tags=["policies"])
    get_db = database.dependency

    def visible(p: Principal, owner_id: str) -> bool:
        return p.role in STAFF or owner_id == p.sub

    def load_policy(db: Session, policy_id: str, p: Principal) -> Policy:
        policy = db.get(Policy, policy_id)
        if policy is None or not visible(p, policy.customer_user_id):
            raise HTTPException(404, "Policy not found")
        return policy

    @router.post("/quotes", status_code=201, response_model=QuoteOut)
    def create_quote(
        body: QuoteRequest,
        request: Request,
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        q = service.create_quote(db, bus, customers, premiums, p, body, rid=request_id(request))
        return service.quote_out(q)

    @router.get("/quotes", response_model=list[QuoteOut])
    def list_quotes(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        stmt = select(Quote).order_by(Quote.created_at.desc()).limit(200)
        if p.role not in STAFF:
            stmt = stmt.where(Quote.customer_user_id == p.sub)
        return [service.quote_out(q) for q in db.scalars(stmt).all()]

    @router.get("/quotes/{quote_id}", response_model=QuoteOut)
    def get_quote(quote_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        q = db.get(Quote, quote_id)
        if q is None or not visible(p, q.customer_user_id):
            raise HTTPException(404, "Quote not found")
        return service.quote_out(q)

    @router.post("/policies", status_code=201, response_model=PolicyOut)
    def apply(
        body: ApplicationRequest,
        request: Request,
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        return service.apply(db, bus, customers, p, body, rid=request_id(request))

    @router.get("/policies", response_model=list[PolicyOut])
    def list_policies(
        status: PolicyStatus | None = None,
        limit: int = Query(100, ge=1, le=200),
        p: Principal = Depends(get_principal),
        db: Session = Depends(get_db),
    ):
        stmt = select(Policy).order_by(Policy.submitted_at.desc()).limit(limit)
        if p.role not in STAFF:
            stmt = stmt.where(Policy.customer_user_id == p.sub)
        if status:
            stmt = stmt.where(Policy.status == status)
        return db.scalars(stmt).all()

    @router.get("/policies/{policy_id}", response_model=PolicyOut)
    def get_policy(policy_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        return load_policy(db, policy_id, p)

    @router.get("/policies/{policy_id}/history", response_model=list[StatusChangeOut])
    def get_history(policy_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        load_policy(db, policy_id, p)
        return db.scalars(
            select(PolicyStatusHistory)
            .where(PolicyStatusHistory.policy_id == policy_id)
            .order_by(PolicyStatusHistory.at)
        ).all()

    @router.post("/internal/policies/{policy_id}/decision", response_model=PolicyOut)
    def decide(
        policy_id: str,
        body: DecisionRequest,
        request: Request,
        p: Principal = Depends(require_roles(SERVICE, ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        policy = load_policy(db, policy_id, p)
        return service.decide(db, bus, policy, body, rid=request_id(request))

    return router
