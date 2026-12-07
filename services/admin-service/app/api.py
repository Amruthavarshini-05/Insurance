from fastapi import APIRouter, Depends, HTTPException, Query, Request
from insurance_common.app import request_id
from insurance_common.audit import audit
from insurance_common.auth import ADMIN, UNDERWRITER, Principal, require_roles
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Campaign, EventLog, PolicyReview
from .reports import summarize
from .schemas import CampaignOut, CampaignRequest, EventRecord, PolicySummary, ReviewOut, ReviewRequest, Summary

SERVICE_NAME = "admin-service"


def build_router(database, policies, notifications) -> APIRouter:
    router = APIRouter(tags=["admin"])
    get_db = database.dependency
    staff = require_roles(ADMIN, UNDERWRITER)
    admin_only = require_roles(ADMIN)

    @router.get("/admin/policies/pending", response_model=list[PolicySummary])
    def pending(request: Request, _p: Principal = Depends(staff)):
        return policies.pending(request_id=request_id(request))

    @router.post("/admin/policies/{policy_id}/review", response_model=ReviewOut)
    def review(
        policy_id: str,
        body: ReviewRequest,
        request: Request,
        p: Principal = Depends(staff),
        db: Session = Depends(get_db),
    ):
        reason = (body.reason or "").strip() or None
        if body.decision == "REJECT" and (reason is None or len(reason) < 10):
            raise HTTPException(422, "A rejection reason of at least 10 characters is required (BR-P3)")
        rid = request_id(request)
        policy = policies.decide(policy_id, body.decision, reason, p.sub, request_id=rid)
        record = PolicyReview(
            policy_id=policy_id,
            policy_number=policy["policy_number"],
            decision=body.decision,
            reason=reason,
            reviewer_user_id=p.sub,
            resulting_status=policy["status"],
        )
        db.add(record)
        db.commit()
        audit(
            "policy.review",
            service=SERVICE_NAME,
            actor=p.sub,
            role=p.role,
            resource=f"policy:{policy_id}",
            request_id=rid,
            decision=body.decision,
            resulting_status=policy["status"],
        )
        return record

    @router.get("/admin/reviews", response_model=list[ReviewOut])
    def reviews(_p: Principal = Depends(staff), db: Session = Depends(get_db)):
        return db.scalars(select(PolicyReview).order_by(PolicyReview.created_at.desc()).limit(200)).all()

    @router.post("/admin/notifications", status_code=201, response_model=CampaignOut)
    def send(
        body: CampaignRequest, request: Request, p: Principal = Depends(admin_only), db: Session = Depends(get_db)
    ):
        rid = request_id(request)
        result = notifications.send(
            {
                "audience": body.audience,
                "recipient_user_id": body.recipient_user_id,
                "channels": body.channels,
                "subject": body.subject,
                "body": body.body,
                "sent_by": p.sub,
            },
            request_id=rid,
        )
        campaign = Campaign(
            audience=body.audience,
            recipient_user_id=body.recipient_user_id,
            subject=body.subject,
            body=body.body,
            channels=body.channels,
            sent_by=p.sub,
            notification_id=result["id"],
            delivered_count=result.get("delivered_count", 0),
        )
        db.add(campaign)
        db.commit()
        audit(
            "notification.campaign",
            service=SERVICE_NAME,
            actor=p.sub,
            role=p.role,
            resource=f"campaign:{campaign.id}",
            request_id=rid,
            audience=body.audience,
        )
        return campaign

    @router.get("/admin/notifications", response_model=list[CampaignOut])
    def campaigns(_p: Principal = Depends(admin_only), db: Session = Depends(get_db)):
        return db.scalars(select(Campaign).order_by(Campaign.created_at.desc()).limit(200)).all()

    @router.get("/admin/reports/summary", response_model=Summary)
    def summary(_p: Principal = Depends(staff), db: Session = Depends(get_db)):
        return summarize(db.scalars(select(EventLog)).all())

    @router.get("/admin/events", response_model=list[EventRecord])
    def events(
        limit: int = Query(100, ge=1, le=500),
        type: str | None = Query(default=None, max_length=48),
        _p: Principal = Depends(admin_only),
        db: Session = Depends(get_db),
    ):
        stmt = select(EventLog).order_by(EventLog.received_at.desc()).limit(limit)
        if type:
            stmt = stmt.where(EventLog.type == type)
        return db.scalars(stmt).all()

    return router
