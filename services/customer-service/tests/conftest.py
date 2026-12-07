import pytest
from insurance_common.testing import set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import InMemoryBus  # noqa: E402

from app.main import create_app  # noqa: E402
from app.storage import MemoryBlobStore  # noqa: E402

from .fakes import FakeLLM  # noqa: E402

VALID = {
    "full_name": "Asha Test",
    "date_of_birth": "1990-05-17",
    "phone": "+919876543210",
    "address_line": "12 MG Road",
    "city": "Bengaluru",
    "state": "Karnataka",
    "postal_code": "560001",
    "occupation_class": "LOW",
    "smoker": False,
}


@pytest.fixture
def bus():
    return InMemoryBus("customer-service")


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def blobs():
    return MemoryBlobStore("insurance-kyc")


@pytest.fixture
def client(bus, blobs, llm):
    with TestClient(create_app("sqlite://", bus, blobs, llm)) as c:
        yield c
