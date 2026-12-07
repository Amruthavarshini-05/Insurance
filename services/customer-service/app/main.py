import os

from insurance_common.app import base_app
from insurance_common.audit import log
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from .api import build_router
from .llm import LLMError, LLMUnavailable, build_llm
from .models import Base, upgrade_schema
from .reading import ocr_available
from .storage import build_blob_store


class _UnconfiguredLLM:
    """Without Azure AI settings, KYC still runs pattern + keyword checks and sends documents to a person."""

    def __init__(self, reason: str):
        self.reason = reason

    def chat(self, messages):
        raise LLMUnavailable(self.reason)


def create_app(database_url: str | None = None, bus=None, blobs=None, llm=None):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./customer.db"), Base.metadata)
    database.create_all()
    added = upgrade_schema(database.engine)
    if added:
        log("schema.upgraded", table="customers", columns=added)
    bus = bus or build_bus("customer-service")
    blobs = blobs or build_blob_store()
    if llm is None:
        try:
            llm = build_llm()
        except LLMError as exc:
            log("llm.not_configured", error=str(exc))
            llm = _UnconfiguredLLM(str(exc))
    if not ocr_available():
        log("ocr.unavailable", detail="tesseract not found; photographed ID documents go to manual review")
    app = base_app("customer-service", "Customer Service", on_startup=[bus.start], on_shutdown=[bus.stop])
    app.include_router(build_router(database, bus, blobs, llm))
    return app
