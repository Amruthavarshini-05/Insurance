"""Common FastAPI app wiring: logging, audit middleware, health, error shape, lifecycle."""

from __future__ import annotations

import os
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .audit import AuditMiddleware, configure_logging, log


def base_app(
    service: str,
    title: str,
    version: str = "1.0.0",
    on_startup: list[Callable[[], None]] | None = None,
    on_shutdown: list[Callable[[], None]] | None = None,
) -> FastAPI:
    configure_logging()
    expose_docs = os.getenv("EXPOSE_API_DOCS", "true").lower() == "true"

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        for fn in on_startup or []:
            fn()
        yield
        for fn in on_shutdown or []:
            fn()

    app = FastAPI(
        title=title,
        version=version,
        lifespan=lifespan,
        docs_url="/docs" if expose_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if expose_docs else None,
    )
    app.add_middleware(AuditMiddleware, service=service)

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok", "service": service}

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):  # output guardian: never leak stack traces
        log("unhandled_error", service=service, path=request.url.path, error=type(exc).__name__, detail=str(exc)[:300])
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    return app


def request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)
