import re
import time
from dataclasses import dataclass

from fastapi import HTTPException
from insurance_common.audit import audit, log
from insurance_common.auth import ADMIN, Principal
from insurance_common.guardrails import validate_answer, validate_prompt
from insurance_common.timeutil import utcnow
from sqlalchemy import select
from sqlalchemy.orm import Session

from .guards import NOT_FOUND_TEXT, check_answer, relevant
from .llm import LLMError, LLMUnavailable
from .models import Conversation, Feedback, Message
from .prompt import PROMPT_VERSION, build_messages
from .ratelimit import RateLimiter

SERVICE_NAME = "assistant-service"
HISTORY_TURNS = 3


@dataclass
class Settings:
    top_k: int = 6
    min_vector_score: float = 0.55
    rate_limit_per_min: int = 20


@dataclass
class Deps:
    llm: object
    retriever: object
    settings: Settings
    limiter: RateLimiter


def own_conversation(db: Session, conversation_id: str, p: Principal) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or (conv.user_id != p.sub and p.role != ADMIN):
        raise HTTPException(404, "Conversation not found")
    return conv


def history(db: Session, conv: Conversation) -> list[tuple[str, str]]:
    msgs = db.scalars(
        select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at, Message.role.desc())
    ).all()
    pairs, question = [], None
    for m in msgs:
        if m.role == "user":
            question = m.content
        elif question is not None:
            answer = re.sub(r"\s*\[\d{1,2}\]", "", m.content)
            pairs.append((question, re.sub(r"\s+([.,;:])", r"\1", answer).strip()))
            question = None
    return pairs[-HISTORY_TURNS:]


def ask(db: Session, deps: Deps, p: Principal, token: str, body, rid: str | None = None) -> dict:
    # BR-G1/G2 input guardian: clean, length, injection, PII redaction. Only check.text goes any further.
    check = validate_prompt(body.question)
    if not check.allowed and not check.injection:
        raise HTTPException(422, check.reason)
    question, blocked, suspicious = check.text, bool(check.injection), bool(check.injection)
    if not deps.limiter.allow(p.sub):
        raise HTTPException(429, "Too many questions. Please wait a minute and try again.")

    conv = own_conversation(db, body.conversation_id, p) if body.conversation_id else None
    if conv is not None and conv.user_id != p.sub:
        raise HTTPException(404, "Conversation not found")  # admins read, but only owners continue a chat
    past = history(db, conv) if conv else []
    retrieval_query = f"{past[-1][0]} {question}" if past and len(question.split()) <= 6 else question

    started = time.monotonic()
    model = prompt_tokens = completion_tokens = None
    output_issues: list[str] = []
    if blocked:  # BR-G1: no retrieval, no model call
        hits = []
        audit(
            "guardrail.prompt_blocked",
            service=SERVICE_NAME,
            actor=p.sub,
            role=p.role,
            resource="assistant",
            outcome="BLOCKED",
            request_id=rid,
            rules=check.injection,
        )
    else:
        hits = deps.retriever.search(retrieval_query, token, body.filters.model_dump(), deps.settings.top_k, rid)
    passages = relevant(hits, deps.settings.min_vector_score)
    if blocked:
        answer, citations = check.reason, []
    elif not passages:  # BR-RAG3: nothing relevant → no model call, no guessing
        answer, citations = NOT_FOUND_TEXT, []
    else:
        try:
            result = deps.llm.chat(build_messages(question, passages, past))
        except LLMUnavailable as exc:
            log("llm.unavailable", error=str(exc), request_id=rid)
            raise HTTPException(503, "The assistant is busy right now. Please try again in a moment.") from exc
        except LLMError as exc:
            log("llm.error", error=str(exc), request_id=rid)
            raise HTTPException(503, "The assistant is not available. Please contact support.") from exc
        answer, citations = check_answer(result.text, passages)
        if citations:  # BR-G3 output guardian: PII, links, promises, prompt leaks
            verdict = validate_answer(answer)
            output_issues = verdict.issues
            answer, citations = (verdict.text, citations) if verdict.ok else (verdict.text, [])
            if output_issues:
                audit(
                    "guardrail.answer",
                    service=SERVICE_NAME,
                    actor=p.sub,
                    role=p.role,
                    resource="assistant",
                    outcome="CHANGED" if verdict.ok else "REPLACED",
                    request_id=rid,
                    issues=output_issues,
                )
        model, prompt_tokens, completion_tokens = result.model, result.prompt_tokens, result.completion_tokens
    latency_ms = int((time.monotonic() - started) * 1000)

    if conv is None:
        conv = Conversation(user_id=p.sub, title=question[:80])
        db.add(conv)
        db.flush()
    now = utcnow()
    db.add(Message(conversation_id=conv.id, role="user", content=question, citations=[], created_at=now))
    reply = Message(
        conversation_id=conv.id,
        role="assistant",
        content=answer,
        citations=citations,
        grounded=bool(citations),
        retrieved=[
            {
                "chunk_id": h["chunk_id"],
                "document_id": h["document_id"],
                "keyword_score": h["keyword_score"],
                "vector_score": h["vector_score"],
            }
            for h in passages
        ],
        model=model,
        prompt_version=PROMPT_VERSION if model else None,
        latency_ms=latency_ms,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        created_at=now,
    )
    db.add(reply)
    conv.updated_at = now
    db.commit()
    # BR-RAG7: ids, model, tokens and latency only; never the question or answer text
    audit(
        "assistant.ask",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"conversation:{conv.id}",
        request_id=rid,
        message_id=reply.id,
        documents=sorted({c["document_id"] for c in citations}),
        retrieved=len(passages),
        grounded=bool(citations),
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        latency_ms=latency_ms,
        suspicious_input=suspicious,
        input_blocked=blocked,
        input_redacted=check.redacted,
        output_issues=output_issues,
    )
    return {
        "conversation_id": conv.id,
        "message_id": reply.id,
        "answer": answer,
        "citations": citations,
        "grounded": bool(citations),
        "model": model,
        "latency_ms": latency_ms,
    }


def give_feedback(db: Session, p: Principal, body) -> Feedback:
    msg = db.get(Message, body.message_id)
    conv = db.get(Conversation, msg.conversation_id) if msg else None
    if msg is None or msg.role != "assistant" or conv is None or conv.user_id != p.sub:
        raise HTTPException(404, "Message not found")
    fb = db.scalar(select(Feedback).where(Feedback.message_id == msg.id, Feedback.user_id == p.sub))
    if fb is None:
        fb = Feedback(message_id=msg.id, user_id=p.sub, rating=body.rating, comment=body.comment)
        db.add(fb)
    else:
        fb.rating, fb.comment, fb.created_at = body.rating, body.comment, utcnow()
    db.commit()
    audit(
        "assistant.feedback",
        service=SERVICE_NAME,
        actor=p.sub,
        role=p.role,
        resource=f"message:{msg.id}",
        rating=body.rating,
    )
    return fb


def feedback_review(db: Session) -> list[dict]:
    rows = []
    for fb in db.scalars(select(Feedback).order_by(Feedback.created_at.desc()).limit(200)).all():
        answer = db.get(Message, fb.message_id)
        question = db.scalar(
            select(Message)
            .where(
                Message.conversation_id == answer.conversation_id,
                Message.role == "user",
                Message.created_at <= answer.created_at,
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        rows.append(
            {
                "id": fb.id,
                "message_id": fb.message_id,
                "rating": fb.rating,
                "comment": fb.comment,
                "created_at": fb.created_at,
                "user_id": fb.user_id,
                "question": question.content if question else "",
                "answer": answer.content,
                "grounded": answer.grounded,
                "model": answer.model,
            }
        )
    return rows
