import pytest
from insurance_common.testing import auth_header, set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import InMemoryBus  # noqa: E402

from app.main import create_app  # noqa: E402

from .fakes import FakeCustomers, FakePremiums  # noqa: E402

CUST = auth_header("CUSTOMER", "user-1")
CUST2 = auth_header("CUSTOMER", "user-2")
ADMIN = auth_header("ADMIN", "admin-1")
SVC = auth_header("SERVICE", "service:admin-service")
QUOTE_REQ = {"product_code": "TERM_LIFE", "sum_insured": 1000000, "term_years": 20}


@pytest.fixture
def bus():
    return InMemoryBus("policy-service")


@pytest.fixture
def premiums():
    return FakePremiums()


@pytest.fixture
def customers():
    return FakeCustomers()


@pytest.fixture
def client(bus, premiums, customers):
    with TestClient(create_app("sqlite://", bus, customers, premiums)) as c:
        yield c


def make_quote(client, headers=CUST):
    r = client.post("/quotes", json=QUOTE_REQ, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def make_policy(client, headers=CUST):
    q = make_quote(client, headers)
    r = client.post(
        "/policies",
        headers=headers,
        json={
            "quote_id": q["id"],
            "nominee_name": "Ravi Test",
            "nominee_relationship": "SPOUSE",
            "declarations_accepted": True,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def decide(client, policy_id, decision="APPROVE", reason=None, headers=SVC):
    return client.post(
        f"/internal/policies/{policy_id}/decision",
        headers=headers,
        json={"decision": decision, "reason": reason, "decided_by": "admin-1"},
    )
