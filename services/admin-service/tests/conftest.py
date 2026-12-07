import pytest
from fastapi import HTTPException
from insurance_common.testing import auth_header, set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import InMemoryBus  # noqa: E402

from app.main import create_app  # noqa: E402

ADMIN = auth_header("ADMIN", "admin-1")
UW = auth_header("UNDERWRITER", "uw-1")
CUST = auth_header("CUSTOMER", "user-1")

PENDING = {
    "id": "pol-1",
    "policy_number": "POL-2026-1A2B3C4D",
    "customer_name": "Asha Test",
    "customer_user_id": "user-1",
    "product_code": "TERM_LIFE",
    "sum_insured": "1000000.00",
    "term_years": 20,
    "annual_premium": "2000.00",
    "status": "PENDING_REVIEW",
    "nominee_name": "Ravi Test",
    "submitted_at": "2026-12-01T09:00:00+00:00",
}


class FakePolicies:
    def __init__(self):
        self.store = {"pol-1": dict(PENDING)}
        self.decisions = []

    def pending(self, request_id=None):
        return [p for p in self.store.values() if p["status"] == "PENDING_REVIEW"]

    def decide(self, policy_id, decision, reason, decided_by, request_id=None):
        self.decisions.append((policy_id, decision, reason, decided_by))
        policy = self.store.get(policy_id)
        if policy is None:
            raise HTTPException(404, "Policy not found")
        if policy["status"] != "PENDING_REVIEW":
            raise HTTPException(409, "Policy is not pending")
        policy["status"] = "APPROVED" if decision == "APPROVE" else "REJECTED"
        return policy


class FakeNotifications:
    def __init__(self):
        self.sent = []

    def send(self, payload, request_id=None):
        self.sent.append(payload)
        return {"id": f"notif-{len(self.sent)}", "delivered_count": 3 if payload["audience"] == "ALL_CUSTOMERS" else 1}


@pytest.fixture
def bus():
    return InMemoryBus("admin-service")


@pytest.fixture
def policies():
    return FakePolicies()


@pytest.fixture
def notifications():
    return FakeNotifications()


@pytest.fixture
def client(bus, policies, notifications):
    with TestClient(create_app("sqlite://", bus, policies, notifications)) as c:
        yield c
