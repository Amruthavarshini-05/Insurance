import os

from insurance_common.app import base_app
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from . import service
from .api import build_router
from .clients import CustomerClient, PremiumClient
from .models import Base


def create_app(database_url: str | None = None, bus=None, customers=None, premiums=None):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./policy.db"), Base.metadata)
    database.create_all()
    bus = bus or build_bus("policy-service")
    customers = customers or CustomerClient(os.getenv("CUSTOMER_SERVICE_URL", "http://localhost:8002"))
    premiums = premiums or PremiumClient(os.getenv("PREMIUM_SERVICE_URL", "http://localhost:8004"))

    def on_payment_succeeded(event):
        with database.session() as db:
            service.activate_from_payment(db, bus, event)

    bus.subscribe("policy-service", {"payment.succeeded"}, on_payment_succeeded)
    app = base_app("policy-service", "Policy Service", on_startup=[bus.start], on_shutdown=[bus.stop])
    app.include_router(build_router(database, bus, customers, premiums))
    app.state.database = database
    return app
