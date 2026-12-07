import os

from insurance_common.app import base_app
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from .api import build_router
from .clients import NotificationClient, PolicyClient
from .models import Base, EventLog

TRACKED_EVENTS = {
    "user.registered",
    "customer.created",
    "customer.updated",
    "premium.rules.updated",
    "quote.created",
    "policy.submitted",
    "policy.approved",
    "policy.rejected",
    "policy.activated",
    "payment.succeeded",
    "payment.failed",
    "claim.submitted",
    "claim.action_required",
    "claim.ready_for_review",
    "claim.approved",
    "claim.rejected",
    "kyc.verified",
    "kyc.rejected",
    "kyc.needs_review",
}


def create_app(database_url: str | None = None, bus=None, policies=None, notifications=None):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./admin.db"), Base.metadata)
    database.create_all()
    bus = bus or build_bus("admin-service")
    policies = policies or PolicyClient(os.getenv("POLICY_SERVICE_URL", "http://localhost:8003"))
    notifications = notifications or NotificationClient(os.getenv("NOTIFICATION_SERVICE_URL", "http://localhost:8006"))

    def record(event):
        with database.session() as db:
            if db.get(EventLog, event.event_id) is None:  # idempotent
                db.add(
                    EventLog(
                        event_id=event.event_id,
                        type=event.type,
                        producer=event.producer,
                        occurred_at=event.occurred_at,
                        data=event.data,
                    )
                )
                db.commit()

    bus.subscribe("admin-service", TRACKED_EVENTS, record)
    app = base_app("admin-service", "Admin Service", on_startup=[bus.start], on_shutdown=[bus.stop])
    app.include_router(build_router(database, policies, notifications))
    return app
