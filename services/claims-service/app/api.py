from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from insurance_common.app import request_id
from insurance_common.auth import ADMIN, CUSTOMER, UNDERWRITER, Principal, get_principal, require_roles
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import service
from .models import Claim
from .reading import MAX_BYTES
from .requirements import DOC_SPECS, requirements
from .schemas import ClaimCreate, DecisionRequest

STATUSES = {"DRAFT", "AI_REVIEW", "ACTION_REQUIRED", "PENDING_APPROVAL", "APPROVED", "REJECTED"}
PRODUCTS = {"TERM_LIFE", "HEALTH", "MOTOR"}


def build_router(database, bus, policies, blobs, llm) -> APIRouter:
    router = APIRouter(tags=["claims"])
    get_db = database.dependency
    staff = require_roles(ADMIN, UNDERWRITER)

    def review_later(tasks: BackgroundTasks, claim_id: str, actor: str, revalidate: bool, rid):
        tasks.add_task(service.run_review, database, bus, blobs, llm, claim_id, actor, revalidate, rid)

    @router.get("/claims/requirements")
    def claim_requirements(product_code: str | None = Query(None), p: Principal = Depends(get_principal)):
        if product_code is not None and product_code not in PRODUCTS:
            raise HTTPException(422, "Unknown product_code")
        return requirements(product_code)

    @router.post("/claims", status_code=201)
    def file_claim(
        body: ClaimCreate,
        request: Request,
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        c = service.file_claim(db, policies, p, body, rid=request_id(request))
        return service.claim_view(db, c)

    @router.get("/claims")
    def list_claims(
        status: str | None = Query(None), p: Principal = Depends(get_principal), db: Session = Depends(get_db)
    ):
        if status is not None and status not in STATUSES:
            raise HTTPException(422, "Unknown status")
        stmt = select(Claim).order_by(Claim.created_at.desc()).limit(200)
        if not p.is_staff:
            stmt = stmt.where(Claim.customer_user_id == p.sub)
        if status:
            stmt = stmt.where(Claim.status == status)
        return [service.summary_view(c) for c in db.scalars(stmt)]

    @router.get("/claims/cover")
    def cover(
        request: Request,
        policy_id: str = Query(..., min_length=1, max_length=64),
        p: Principal = Depends(get_principal),
        db: Session = Depends(get_db),
    ):
        return service.cover_for_policy(db, policies, p, policy_id, rid=request_id(request))

    @router.get("/claims/{claim_id}")
    def get_claim(claim_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        return service.claim_view(db, service.load_claim(db, claim_id, p))

    @router.post("/claims/{claim_id}/documents", status_code=201)
    async def upload(
        claim_id: str,
        request: Request,
        doc_type: str = Form(...),
        file: UploadFile = File(...),
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        if doc_type not in DOC_SPECS:
            raise HTTPException(422, "Unknown doc_type")
        data = await file.read(MAX_BYTES + 1)
        doc = service.upload_document(
            db, blobs, llm, p, claim_id, doc_type, file.filename or "upload", data, rid=request_id(request)
        )
        return service.document_view(doc)

    @router.get("/claims/{claim_id}/documents/{document_id}/file")
    def download(claim_id: str, document_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        doc, data = service.download(db, blobs, p, claim_id, document_id)
        return Response(
            data,
            media_type=doc.content_type,
            headers={
                "Content-Disposition": f'inline; filename="{doc.filename}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @router.post("/claims/{claim_id}/submit", status_code=202)
    def submit(
        claim_id: str,
        request: Request,
        tasks: BackgroundTasks,
        p: Principal = Depends(require_roles(CUSTOMER)),
        db: Session = Depends(get_db),
    ):
        rid = request_id(request)
        c = service.submit(db, bus, p, claim_id, rid=rid)
        review_later(tasks, c.id, "ai-review", False, rid)
        return service.claim_view(db, c)

    @router.get("/claims/{claim_id}/review")
    def review(claim_id: str, p: Principal = Depends(staff), db: Session = Depends(get_db)):
        return service.review_view(db, service.load_claim(db, claim_id, p, "review"))

    @router.post("/claims/{claim_id}/decision")
    def decide(
        claim_id: str,
        body: DecisionRequest,
        request: Request,
        p: Principal = Depends(staff),
        db: Session = Depends(get_db),
    ):
        c = service.decide(db, bus, p, claim_id, body, rid=request_id(request))
        return service.review_view(db, c)

    @router.post("/claims/{claim_id}/revalidate", status_code=202)
    def revalidate(
        claim_id: str,
        request: Request,
        tasks: BackgroundTasks,
        p: Principal = Depends(staff),
        db: Session = Depends(get_db),
    ):
        rid = request_id(request)
        c = service.start_revalidation(db, p, claim_id, rid=rid)
        review_later(tasks, c.id, p.sub, True, rid)
        return service.review_view(db, c)

    return router
