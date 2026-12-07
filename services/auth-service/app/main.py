import os

from insurance_common.app import base_app
from insurance_common.auth import jwt_secret
from insurance_common.db import Database
from insurance_common.events import build_bus

from .api import build_router
from .models import Base
from .service import bootstrap_admin


def create_app(database_url: str | None = None, bus=None):
    jwt_secret()  # guardian: refuse to start without a strong secret
    database = Database(database_url or os.getenv("DATABASE_URL", "sqlite:///./auth.db"), Base.metadata)
    database.create_all()
    bus = bus or build_bus("auth-service")
    with database.session() as db:
        bootstrap_admin(db, bus)
    app = base_app("auth-service", "Auth/Identity Service", on_startup=[bus.start], on_shutdown=[bus.stop])
    app.include_router(build_router(database, bus))
    app.state.database = database
    app.state.bus = bus
    return app
