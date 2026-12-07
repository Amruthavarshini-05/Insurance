from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from insurance_common.access import authorize
from insurance_common.app import request_id
from insurance_common.audit import audit
from insurance_common.auth import ADMIN, CUSTOMER, SERVICE, UNDERWRITER, Principal, require_roles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import kyc_service
from .models import Customer
from .reading import MAX_BYTES
from .schemas import CustomerCreate, CustomerOut, CustomerUpdate, KycDecision

SERVICE_NAME = "customer-service"


def build_router(database, bus, blobs, llm) -> APIRouter:
    router = APIRouter(tags=["customers"])
    get_db = database.dependency

    def find_by_user(db: Session, user_id: str) -> Customer | None:
        return db.scalar(select(Customer).where(Customer.user_id == user_id))

    @router.post("/customers/me", status_code=201, response_model=CustomerOut)
    def create_profile(
        body: CustomerCreate,
        request: Request,
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        if find_by_user(db, p.sub):
            raise HTTPException(409, "Profile already exists (BR-C2)")
        if not p.email:
            raise HTTPException(422, "Token has no email claim")
        customer = Customer(user_id=p.sub, email=p.email, country="IN", **body.model_dump())
        db.add(customer)
        db.commit()
        audit(
            "customer.create",
            service=SERVICE_NAME,
            actor=p.sub,
            role=p.role,
            resource=f"customer:{customer.id}",
            request_id=request_id(request),
        )
        bus.publish(
            "customer.created", {"customer_id": customer.id, "user_id": p.sub}, correlation_id=request_id(request)
        )
        return customer

    @router.get("/customers/me", response_model=CustomerOut)
    def get_profile(p: Principal = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
        customer = find_by_user(db, p.sub)
        if customer is None:
            raise HTTPException(404, "Profile not found")
        return customer

    @router.put("/customers/me", response_model=CustomerOut)
    def update_profile(
        body: CustomerUpdate,
        request: Request,
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        customer = find_by_user(db, p.sub)
        if customer is None:
            raise HTTPException(404, "Profile not found")
        changed = []
        for field, value in body.model_dump().items():
            if getattr(customer, field) != value:
                setattr(customer, field, value)
                changed.append(field)
        kyc_reset = "full_name" in changed and kyc_service.reset_after_name_change(db, customer)
        db.commit()
        if kyc_reset:
            audit(
                "kyc.reset",
                service=SERVICE_NAME,
                actor=p.sub,
                role=p.role,
                resource=f"customer:{customer.id}",
                request_id=request_id(request),
                reason="name changed",
            )
        audit(
            "customer.update",
            service=SERVICE_NAME,
            actor=p.sub,
            role=p.role,
            resource=f"customer:{customer.id}",
            request_id=request_id(request),
            fields=changed,
        )
        bus.publish(
            "customer.updated",
            {"customer_id": customer.id, "user_id": p.sub, "fields": changed},
            correlation_id=request_id(request),
        )
        return customer

    @router.get("/customers", response_model=list[CustomerOut])
    def list_customers(
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
        _p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        return db.scalars(select(Customer).order_by(Customer.created_at.desc()).limit(limit).offset(offset)).all()

    # ---------------- KYC (customer)
    def own_customer(db: Session, p: Principal) -> Customer:
        customer = find_by_user(db, p.sub)
        if customer is None:
            raise HTTPException(404, "Complete your profile first, then upload KYC documents")
        return customer

    @router.get("/customers/me/kyc")
    def my_kyc(p: Principal = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
        return kyc_service.kyc_view(db, own_customer(db, p))

    @router.post("/customers/me/kyc/documents", status_code=201)
    async def upload_kyc(
        request: Request,
        doc_type: str = Form(...),
        file: UploadFile = File(...),
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        data = await file.read(MAX_BYTES + 1)
        doc = kyc_service.upload(
            db,
            blobs,
            llm,
            bus,
            p,
            own_customer(db, p),
            doc_type,
            file.filename or "upload",
            data,
            rid=request_id(request),
        )
        return kyc_service.document_view(doc)

    @router.get("/customers/me/kyc/documents/{document_id}/file")
    def my_kyc_file(document_id: str, p: Principal = Depends(require_roles(CUSTOMER)), db: Session = Depends(get_db)):
        doc, data = kyc_service.download(db, blobs, p, own_customer(db, p), document_id)
        return file_response(doc, data)

    # ---------------- KYC (staff)
    def customer_or_404(db: Session, customer_id: str) -> Customer:
        customer = db.get(Customer, customer_id)
        if customer is None:
            raise HTTPException(404, "Customer not found")
        return customer

    @router.get("/kyc")
    def kyc_cases(
        status: str | None = Query(None, pattern="^(NOT_STARTED|PENDING|VERIFIED|REJECTED)$"),
        needs_review: bool = Query(False),
        p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        authorize(p, "kyc", "read")
        stmt = select(Customer).order_by(Customer.kyc_updated_at.desc().nulls_last()).limit(200)
        if status:
            stmt = stmt.where(Customer.kyc_status == status)
        cases = [kyc_service.case_summary(db, c) for c in db.scalars(stmt)]
        return [c for c in cases if c["needs_review"]] if needs_review else cases

    @router.get("/kyc/{customer_id}")
    def kyc_case(
        customer_id: str, p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)), db: Session = Depends(get_db)
    ):
        authorize(p, "kyc", "read")
        return kyc_service.case_view(db, customer_or_404(db, customer_id))

    @router.get("/kyc/{customer_id}/documents/{document_id}/file")
    def kyc_file(
        customer_id: str,
        document_id: str,
        p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        doc, data = kyc_service.download(db, blobs, p, customer_or_404(db, customer_id), document_id)
        return file_response(doc, data)

    @router.post("/kyc/{customer_id}/documents/{document_id}/decision")
    def kyc_decide(
        customer_id: str,
        document_id: str,
        body: KycDecision,
        request: Request,
        p: Principal = Depends(require_roles(ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        customer = customer_or_404(db, customer_id)
        kyc_service.decide(db, bus, p, customer, document_id, body, rid=request_id(request))
        return kyc_service.case_view(db, customer)

    def file_response(doc, data: bytes) -> Response:
        return Response(
            data,
            media_type=doc.content_type,
            headers={
                "Content-Disposition": f'inline; filename="{doc.filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @router.get("/internal/customers/by-user/{user_id}", response_model=CustomerOut)
    def by_user(
        user_id: str,
        _p: Principal = Depends(require_roles(SERVICE, ADMIN, UNDERWRITER)),
        db: Session = Depends(get_db),
    ):
        customer = find_by_user(db, user_id)
        if customer is None:
            raise HTTPException(404, "Customer profile not found")
        return customer

    return router
