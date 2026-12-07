import pytest
from insurance_common.testing import auth_header, set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import InMemoryBus  # noqa: E402

from app.main import create_app  # noqa: E402

CUST = auth_header("CUSTOMER", "user-1")
CUST2 = auth_header("CUSTOMER", "user-2")
ADMIN = auth_header("ADMIN", "admin-1")


def policy(pid, status="APPROVED", owner="user-1"):
    return {
        "id": pid,
        "policy_number": f"POL-2026-{pid.upper():0>8}"[:17],
        "customer_user_id": owner,
        "status": status,
        "annual_premium": "2000.00",
        "customer_email": "asha@example.com",
        "customer_name": "Asha Test",
        "product_code": "TERM_LIFE",
    }


class FakePolicies:
    def __init__(self):
        self.policies = {
            "p1": policy("p1"),
            "p2": policy("p2", status="PENDING_REVIEW"),
            "p3": policy("p3", owner="user-2"),
            "p4": policy("p4"),
        }

    def get(self, policy_id, request_id=None):
        return self.policies.get(policy_id)


@pytest.fixture
def bus():
    return InMemoryBus("payment-service")


@pytest.fixture
def client(bus):
    with TestClient(create_app("sqlite://", bus, FakePolicies())) as c:
        yield c


def pay(client, policy_id="p1", key="key-00000001", token="tok_visa_ok", headers=CUST, **extra):
    h = {**headers}
    if key:
        h["Idempotency-Key"] = key
    return client.post(
        "/payments", headers=h, json={"policy_id": policy_id, "method": "CARD", "payment_token": token, **extra}
    )
