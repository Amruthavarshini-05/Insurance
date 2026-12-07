import os

from insurance_common.app import base_app
from insurance_common.audit import log
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from .api import build_router
from .clients import PolicyClient
from .llm import LLMError, LLMUnavailable, build_llm
from .models import Base
from .reading import ocr_available
from .storage import build_blob_store


class _UnconfiguredLLM:
    """Until Azure AI settings are filled in, documents are stored and marked UNVERIFIED for a human."""

    def __init__(self, reason: str):
        self.reason = reason

    def chat(self, messages):
        raise LLMUnavailable(self.reason)


def create_app(database_url: str | None = None, bus=None, policies=None, blobs=None, llm=None):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./claims.db"), Base.metadata)
    database.create_all()
    bus = bus or build_bus("claims-service")
    policies = policies or PolicyClient(os.getenv("POLICY_SERVICE_URL", "http://localhost:8003"))
    blobs = blobs or build_blob_store()
    if llm is None:
        try:
            llm = build_llm()
        except LLMError as exc:
            log("llm.not_configured", error=str(exc))
            llm = _UnconfiguredLLM(str(exc))
    if not ocr_available():
        log("ocr.unavailable", detail="tesseract not found; photos and scanned PDFs will be UNVERIFIED")
    app = base_app("claims-service", "Claims Service", on_startup=[bus.start], on_shutdown=[bus.stop])
    app.include_router(build_router(database, bus, policies, blobs, llm))
    return app
