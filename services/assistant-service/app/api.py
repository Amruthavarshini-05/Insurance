from fastapi import APIRouter, Depends, Request
from insurance_common.app import request_id
from insurance_common.auth import ADMIN, CUSTOMER, UNDERWRITER, Principal, get_principal, require_roles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import service
from .models import Conversation, Message
from .schemas import (
    AskRequest,
    AskResponse,
    ConversationOut,
    ConversationSummary,
    FeedbackOut,
    FeedbackRequest,
    FeedbackReview,
)


def build_router(database, deps: service.Deps) -> APIRouter:
    router = APIRouter(tags=["assistant"])
    get_db = database.dependency

    def summary(db: Session, c: Conversation) -> dict:
        count = db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id == c.id))
        return {
            "id": c.id,
            "title": c.title,
            "message_count": count,
            "created_at": c.created_at,
            "updated_at": c.updated_at,
        }

    @router.post("/assistant/ask", response_model=AskResponse)
    def ask(
        body: AskRequest,
        request: Request,
        p: Principal = Depends(require_roles(CUSTOMER, UNDERWRITER, ADMIN)),
        db: Session = Depends(get_db),
    ):
        token = request.headers["authorization"].split(" ", 1)[1]  # present: require_roles verified it
        return service.ask(db, deps, p, token, body, rid=request_id(request))

    @router.get("/assistant/conversations", response_model=list[ConversationSummary])
    def conversations(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(Conversation).where(Conversation.user_id == p.sub).order_by(Conversation.updated_at.desc()).limit(50)
        ).all()
        return [summary(db, c) for c in rows]

    @router.get("/assistant/conversations/{conversation_id}", response_model=ConversationOut)
    def conversation(conversation_id: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        c = service.own_conversation(db, conversation_id, p)
        msgs = db.scalars(
            select(Message).where(Message.conversation_id == c.id).order_by(Message.created_at, Message.role.desc())
        ).all()
        return {**summary(db, c), "messages": msgs}

    @router.post("/assistant/feedback", status_code=201, response_model=FeedbackOut)
    def feedback(body: FeedbackRequest, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
        return service.give_feedback(db, p, body)

    @router.get("/assistant/feedback", response_model=list[FeedbackReview])
    def feedback_list(_p: Principal = Depends(require_roles(ADMIN)), db: Session = Depends(get_db)):
        return service.feedback_review(db)

    return router
