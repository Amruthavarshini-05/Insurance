from datetime import timedelta

import pytest
from insurance_common.testing import auth_header, set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import InMemoryBus  # noqa: E402
from insurance_common.timeutil import business_today  # noqa: E402

from app.main import create_app  # noqa: E402
from app.storage import MemoryBlobStore  # noqa: E402

from .fakes import FakeLLM, FakePolicies  # noqa: E402

CUST = auth_header("CUSTOMER", "user-1")
CUST2 = auth_header("CUSTOMER", "user-2", "ravi@example.com")
ADMIN = auth_header("ADMIN", "admin-1")
UW = auth_header("UNDERWRITER", "uw-1")

TODAY = business_today()
START = TODAY - timedelta(days=200)
END = START + timedelta(days=364)
INCIDENT = TODAY - timedelta(days=100)


def policy(pid, product="HEALTH", status="ACTIVE", owner="user-1", sum_insured="500000.00", start=START):
    return {
        "id": pid,
        "policy_number": f"POL-2026-{pid.upper():0>8}",
        "customer_user_id": owner,
        "customer_name": "Asha Test",
        "customer_email": "asha@example.com",
        "product_code": product,
        "sum_insured": sum_insured,
        "status": status,
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=364)).isoformat(),
        "nominee_name": "Ravi Test",
        "annual_premium": "9000.00",
    }


@pytest.fixture
def policies():
    return FakePolicies(
        {
            "h1": policy("h1"),
            "h2": policy("h2"),
            "m1": policy("m1", "MOTOR"),
            "l1": policy("l1", "TERM_LIFE"),
            "pending": policy("pending", status="APPROVED"),
            "other": policy("other", owner="user-2"),
            "new": policy("new", start=INCIDENT - timedelta(days=10)),
        }
    )


@pytest.fixture
def bus():
    return InMemoryBus("claims-service")


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def blobs():
    return MemoryBlobStore("insurance-claims")


@pytest.fixture
def client(bus, policies, blobs, llm):
    with TestClient(create_app("sqlite://", bus, policies, blobs, llm)) as c:
        yield c


def file_claim(
    client, policy_id="h1", claim_type="HOSPITALISATION", amount="40000", incident=INCIDENT, headers=CUST, **extra
):
    return client.post(
        "/claims",
        headers=headers,
        json={
            "policy_id": policy_id,
            "claim_type": claim_type,
            "incident_date": incident.isoformat(),
            "claimed_amount": amount,
            "description": "Admitted for appendicitis surgery",
            **extra,
        },
    )


def d(delta: int) -> str:
    return (INCIDENT + timedelta(days=delta)).isoformat()


GOOD = {
    "DISCHARGE_SUMMARY": f"Discharge summary\npatient_name: Mrs. Asha Test\nhospital_name: City Hospital\n"
    f"admission_date: {d(0)}\ndischarge_date: {d(3)}\ndiagnosis: Acute appendicitis",
    "HOSPITAL_BILL": f"Final bill\npatient_name: Asha Test\nhospital_name: City Hospital\nbill_number: B-1001\n"
    f"bill_date: {d(3)}\ntotal_amount: Rs. 45,000.00",
    "PAYMENT_RECEIPT": f"Receipt\npayer_name: Asha Test\nreceipt_number: R-77\nreceipt_date: {d(3)}\n"
    f"amount_paid: 45000",
}


def upload(client, claim_id, doc_type, text=None, filename="doc.txt", data=None, headers=CUST):
    content = data if data is not None else (text if text is not None else GOOD[doc_type]).encode()
    return client.post(
        f"/claims/{claim_id}/documents",
        headers=headers,
        data={"doc_type": doc_type},
        files={"file": (filename, content, "application/octet-stream")},
    )


def ready_claim(client, **kw) -> str:
    claim_id = file_claim(client, **kw).json()["id"]
    for doc_type in GOOD:
        assert upload(client, claim_id, doc_type).json()["validation_status"] == "VALID"
    return claim_id
