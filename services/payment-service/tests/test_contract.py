import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import spec_path

from .conftest import CUST, pay

SPEC = spec_path("payment-service")
pytestmark = pytest.mark.contract


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client):
    r = pay(client)
    validate_response(SPEC, "post", "/payments", 201, r.json())
    validate_response(SPEC, "post", "/payments", 200, pay(client).json())
    validate_response(SPEC, "post", "/payments", 409, pay(client, key="other-key-1").json())
    validate_response(SPEC, "get", "/payments", 200, client.get("/payments", headers=CUST).json())
    validate_response(
        SPEC, "get", "/payments/{payment_id}", 200, client.get(f"/payments/{r.json()['id']}", headers=CUST).json()
    )
