import os

from insurance_common.app import base_app
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from .api import build_router
from .clients import PolicyClient
from .models import Base
from .provider import MockProvider


def build_provider():
    name = os.getenv("PAYMENT_PROVIDER", "mock")
    if name == "mock":
        return MockProvider()
    raise RuntimeError(f"Unknown PAYMENT_PROVIDER {name!r}; implement an adapter in app/provider.py")


def create_app(database_url: str | None = None, bus=None, policies=None, provider=None):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./payment.db"), Base.metadata)
    database.create_all()
    bus = bus or build_bus("payment-service")
    policies = policies or PolicyClient(os.getenv("POLICY_SERVICE_URL", "http://localhost:8003"))
    provider = provider or build_provider()
    app = base_app("payment-service", "Payment Service", on_startup=[bus.start], on_shutdown=[bus.stop])
    app.include_router(build_router(database, bus, policies, provider))
    return app
