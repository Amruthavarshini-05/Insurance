import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import spec_path

from .conftest import ADMIN, CUST, QUOTE_REQ, decide, make_policy

SPEC = spec_path("policy-service")
pytestmark = pytest.mark.contract


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client):
    r = client.post("/quotes", json=QUOTE_REQ, headers=CUST)
    validate_response(SPEC, "post", "/quotes", 201, r.json())
    validate_response(SPEC, "get", "/quotes", 200, client.get("/quotes", headers=CUST).json())
    p = make_policy(client)
    validate_response(SPEC, "post", "/policies", 201, p)
    r = decide(client, p["id"])
    validate_response(SPEC, "post", "/internal/policies/{policy_id}/decision", 200, r.json())
    validate_response(SPEC, "post", "/internal/policies/{policy_id}/decision", 409, decide(client, p["id"]).json())
    validate_response(SPEC, "get", "/policies", 200, client.get("/policies", headers=ADMIN).json())
    validate_response(
        SPEC, "get", "/policies/{policy_id}", 200, client.get(f"/policies/{p['id']}", headers=CUST).json()
    )
    validate_response(
        SPEC,
        "get",
        "/policies/{policy_id}/history",
        200,
        client.get(f"/policies/{p['id']}/history", headers=CUST).json(),
    )
