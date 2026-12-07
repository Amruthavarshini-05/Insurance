import pytest
from insurance_common.testing import set_test_env

set_test_env()

from fastapi.testclient import TestClient  # noqa: E402
from insurance_common.events import Event, InMemoryBus  # noqa: E402

from app.embeddings import HashEmbedder  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage import MemoryBlobStore  # noqa: E402

PRODUCTS = [
    {
        "product_code": "TERM_LIFE",
        "name": "Term Life Protect",
        "min_sum_insured": "500000.00",
        "max_sum_insured": "20000000.00",
        "min_term_years": 5,
        "max_term_years": 40,
        "min_age": 18,
        "max_age": 65,
    },
    {
        "product_code": "HEALTH",
        "name": "Health Shield (Individual)",
        "min_sum_insured": "300000.00",
        "max_sum_insured": "10000000.00",
        "min_term_years": 1,
        "max_term_years": 3,
        "min_age": 18,
        "max_age": 75,
    },
]


class FakeCatalog:
    def __init__(self):
        self.items = [dict(p) for p in PRODUCTS]

    def products(self):
        return self.items


POLICY = {
    "policy_id": "pol-1",
    "policy_number": "POL-2026-1A2B3C4D",
    "quote_id": "q-1",
    "customer_user_id": "user-1",
    "customer_email": "asha@example.com",
    "customer_name": "Asha Test",
    "product_code": "TERM_LIFE",
    "sum_insured": "1000000.00",
    "term_years": 20,
    "annual_premium": "2000.00",
    "nominee_name": "Ravi Test",
    "decided_by": "admin-1",
    "reason": None,
    "start_date": None,
    "end_date": None,
    "activated_at": None,
}


def quote_event(user="user-1", quote_id="quote-0001-abcdef"):
    return Event(
        type="quote.created",
        producer="policy-service",
        data={
            "quote_id": quote_id,
            "customer_user_id": user,
            "customer_email": "asha@example.com",
            "customer_name": "Asha Test",
            "product_code": "TERM_LIFE",
            "sum_insured": "1000000.00",
            "term_years": 20,
            "age_at_quote": 35,
            "total_premium": "2000.00",
            "rule_version": 1,
            "valid_until": "2026-12-31T00:00:00+00:00",
            "breakdown": {
                "base_premium": "1200.00",
                "age_factor": "1.30",
                "risk_multiplier": "1.10",
                "loaded_premium": "1716.00",
                "min_premium_applied": True,
                "net_premium": "2000.00",
                "gst_rate": "0",
                "gst": "0.00",
                "total_premium": "2000.00",
            },
        },
    )


def policy_event(type_, **overrides):
    return Event(type=type_, producer="policy-service", data={**POLICY, **overrides})


def payment_event(**overrides):
    return Event(
        type="payment.succeeded",
        producer="payment-service",
        data={
            "payment_id": "pay-1",
            "policy_id": "pol-1",
            "policy_number": "POL-2026-1A2B3C4D",
            "customer_user_id": "user-1",
            "customer_email": "asha@example.com",
            "customer_name": "Asha Test",
            "product_code": "TERM_LIFE",
            "amount": "2000.00",
            "currency": "INR",
            "method": "UPI",
            "provider_ref": "psp_123",
            "failure_reason": None,
            "paid_at": "2026-12-01T10:00:00+00:00",
            **overrides,
        },
    )


@pytest.fixture
def bus():
    return InMemoryBus("document-service")


@pytest.fixture
def catalog():
    return FakeCatalog()


@pytest.fixture
def blob():
    return MemoryBlobStore("test-documents")


@pytest.fixture
def client(bus, catalog, blob):
    app = create_app("sqlite://", bus, catalog, sync_startup=True, blob=blob, embedder=HashEmbedder())
    with TestClient(app) as c:
        yield c
