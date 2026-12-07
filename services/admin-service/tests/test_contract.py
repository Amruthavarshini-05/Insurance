import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.events import Event
from insurance_common.testing import spec_path

from .conftest import ADMIN

SPEC = spec_path("admin-service")
pytestmark = pytest.mark.contract


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client, bus):
    bus.deliver(Event(type="payment.succeeded", producer="t", data={"product_code": "HEALTH", "amount": "10.00"}))
    validate_response(
        SPEC, "get", "/admin/policies/pending", 200, client.get("/admin/policies/pending", headers=ADMIN).json()
    )
    r = client.post("/admin/policies/pol-1/review", headers=ADMIN, json={"decision": "APPROVE"})
    validate_response(SPEC, "post", "/admin/policies/{policy_id}/review", 200, r.json())
    validate_response(SPEC, "get", "/admin/reviews", 200, client.get("/admin/reviews", headers=ADMIN).json())
    r = client.post(
        "/admin/notifications",
        headers=ADMIN,
        json={"audience": "ALL_CUSTOMERS", "subject": "Hello", "body": "World", "channels": ["IN_APP"]},
    )
    validate_response(SPEC, "post", "/admin/notifications", 201, r.json())
    validate_response(
        SPEC, "get", "/admin/notifications", 200, client.get("/admin/notifications", headers=ADMIN).json()
    )
    validate_response(
        SPEC, "get", "/admin/reports/summary", 200, client.get("/admin/reports/summary", headers=ADMIN).json()
    )
    validate_response(SPEC, "get", "/admin/events", 200, client.get("/admin/events", headers=ADMIN).json())
