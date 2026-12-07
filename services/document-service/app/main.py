import os
import threading
import time

from insurance_common.app import base_app
from insurance_common.audit import log
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from .api import build_router
from .clients import CatalogClient
from .doctypes import EVENT_TO_DOCTYPE
from .embeddings import build_embedder
from .generator import Deps, handle_event, refresh_product_terms, reindex_stale
from .migrate import upgrade
from .models import Base
from .storage import build_blob_store


def create_app(
    database_url: str | None = None, bus=None, catalog=None, sync_startup: bool = False, blob=None, embedder=None
):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./document.db"), Base.metadata)
    blob = blob or build_blob_store()
    upgrade(database.engine, blob)  # v1 → v2 schema, moves document text into Blob Storage
    database.create_all()
    bus = bus or build_bus("document-service")
    deps = Deps(blob=blob, embedder=embedder or build_embedder(), bus=bus)
    catalog = catalog or CatalogClient(os.getenv("PREMIUM_SERVICE_URL", "http://localhost:8004"))
    catalog_cache: dict[str, dict] = {}

    def refresh(attempts: int = 1, delay: float = 2.0) -> None:
        for attempt in range(attempts):
            try:
                products = catalog.products()
                catalog_cache.clear()
                catalog_cache.update({p["product_code"]: p for p in products})
                with database.session() as db:
                    refresh_product_terms(db, deps, products)
                return
            except Exception as exc:  # noqa: BLE001 - premium-service or blob storage may not be up yet
                log("product_terms.refresh_failed", attempt=attempt + 1, error=str(exc))
                time.sleep(delay)

    def reindex() -> None:
        try:
            with database.session() as db:
                reindex_stale(db, deps.embedder)
        except Exception as exc:  # noqa: BLE001
            log("reindex_failed", error=str(exc))

    def on_event(event):
        with database.session() as db:
            handle_event(db, deps, event, catalog_cache)

    bus.subscribe("document-service", set(EVENT_TO_DOCTYPE), on_event)
    bus.subscribe("document-service-rules", {"premium.rules.updated"}, lambda _e: refresh())

    def startup():
        if sync_startup:
            reindex()
            refresh()
        else:
            threading.Thread(target=reindex, daemon=True).start()
            threading.Thread(target=refresh, kwargs={"attempts": 30}, daemon=True).start()
        bus.start()

    app = base_app("document-service", "Document / RAG Service", on_startup=[startup], on_shutdown=[bus.stop])
    app.include_router(build_router(database, deps))
    app.state.database = database
    app.state.deps = deps
    return app
