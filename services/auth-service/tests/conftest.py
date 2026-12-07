import pytest
from insurance_common.testing import set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import InMemoryBus  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture
def bus():
    return InMemoryBus("auth-service")


@pytest.fixture
def client(bus, monkeypatch):
    monkeypatch.setenv("BOOTSTRAP_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "AdminPass123")
    app = create_app("sqlite://", bus)
    with TestClient(app) as c:
        yield c


def register(client, email="asha@example.com", password="Secret12345", name="Asha Test"):
    return client.post("/auth/register", json={"email": email, "password": password, "full_name": name})


def login(client, email="asha@example.com", password="Secret12345"):
    return client.post("/auth/login", json={"email": email, "password": password})
