"""Structured JSON audit logging with secret/PII redaction.

Every HTTP request and every business action is written as one JSON line to stdout,
where the platform log collector (e.g. CloudWatch / Cloud Logging / Loki) ships it to
an append-only audit store.
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

SENSITIVE_KEYS = {
    "password",
    "new_password",
    "token",
    "access_token",
    "payment_token",
    "authorization",
    "secret",
    "card_number",
    "cvv",
}

_audit_logger = logging.getLogger("audit")
_app_logger = logging.getLogger("app")


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    for logger in (_audit_logger, _app_logger):
        logger.handlers = [handler]
        logger.setLevel(logging.INFO)
        logger.propagate = False


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("***" if k.lower() in SENSITIVE_KEYS else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def audit(
    action: str,
    *,
    service: str,
    actor: str | None = None,
    role: str | None = None,
    resource: str | None = None,
    outcome: str = "SUCCESS",
    request_id: str | None = None,
    **details: Any,
) -> dict:
    record = {
        "ts": datetime.now(UTC).isoformat(),
        "type": "audit",
        "service": service,
        "action": action,
        "actor": actor,
        "role": role,
        "resource": resource,
        "outcome": outcome,
        "request_id": request_id,
        "details": redact(details),
    }
    _audit_logger.info(json.dumps(record, default=str))
    return record


def log(message: str, **fields: Any) -> None:
    _app_logger.info(json.dumps({"ts": datetime.now(UTC).isoformat(), "msg": message, **redact(fields)}, default=str))


class AuditMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, service: str):
        super().__init__(app)
        self.service = service

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()
        response = await call_next(request)
        if request.url.path != "/health":
            principal = getattr(request.state, "principal", None)
            audit(
                "http.request",
                service=self.service,
                actor=getattr(principal, "sub", None),
                role=getattr(principal, "role", None),
                resource=f"{request.method} {request.url.path}",
                outcome="SUCCESS" if response.status_code < 400 else "FAILURE",
                request_id=request_id,
                status=response.status_code,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
            )
        response.headers["x-request-id"] = request_id
        return response
