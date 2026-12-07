import os

from insurance_common.app import base_app
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from .api import build_router, seed_rules
from .models import Base


def create_app(database_url: str | None = None, bus=None):
    jwt_secret()
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./premium.db"), Base.metadata)
    database.create_all()
    with database.session() as db:
        seed_rules(db)
    bus = bus or build_bus("premium-service")
    app = base_app("premium-service", "Premium Calculation Service", on_startup=[bus.start], on_shutdown=[bus.stop])
    app.include_router(build_router(database, bus))
    return app
