import os

from insurance_common.app import base_app
from insurance_common.audit import log
from insurance_common.auth import jwt_secret
from insurance_common.db import Database

from . import service
from .api import build_router
from .llm import LLMError, build_llm
from .models import Base
from .ratelimit import RateLimiter
from .retrieval import DocumentRetriever


class _UnconfiguredLLM:
    """Lets the service start (and answer 'not found' questions) before Azure settings are filled in."""

    def __init__(self, reason: str):
        self.reason = reason

    def chat(self, messages):
        raise LLMError(self.reason)


def create_app(database_url: str | None = None, llm=None, retriever=None, settings: service.Settings | None = None):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./assistant.db"), Base.metadata)
    database.create_all()
    if llm is None:
        try:
            llm = build_llm()
        except LLMError as exc:
            log("llm.not_configured", error=str(exc))
            llm = _UnconfiguredLLM(str(exc))
    settings = settings or service.Settings(
        top_k=int(os.getenv("RAG_TOP_K", "6")),
        min_vector_score=float(os.getenv("RAG_MIN_VECTOR_SCORE", "0.55")),
        rate_limit_per_min=int(os.getenv("ASSISTANT_RATE_LIMIT_PER_MIN", "20")),
    )
    deps = service.Deps(
        llm=llm,
        retriever=retriever or DocumentRetriever(os.getenv("DOCUMENT_SERVICE_URL", "http://localhost:8007")),
        settings=settings,
        limiter=RateLimiter(settings.rate_limit_per_min),
    )
    app = base_app("assistant-service", "Assistant Service (RAG)")
    app.include_router(build_router(database, deps))
    app.state.database = database
    return app
