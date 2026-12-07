import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import auth_header, spec_path

from .conftest import VALID

SPEC = spec_path("customer-service")
pytestmark = pytest.mark.contract


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client):
    h = auth_header("CUSTOMER", "user-1")
    r = client.post("/customers/me", json=VALID, headers=h)
    validate_response(SPEC, "post", "/customers/me", 201, r.json())
    validate_response(SPEC, "get", "/customers/me", 200, client.get("/customers/me", headers=h).json())
    r = client.get("/customers", headers=auth_header("ADMIN"))
    validate_response(SPEC, "get", "/customers", 200, r.json())
    r = client.get("/internal/customers/by-user/user-1", headers=auth_header("SERVICE"))
    validate_response(SPEC, "get", "/internal/customers/by-user/{user_id}", 200, r.json())


def test_kyc_responses_match_openapi(client):
    from .test_kyc import AADHAAR, CUST, PAN, up

    client.post("/customers/me", json=VALID, headers=CUST)
    validate_response(SPEC, "get", "/customers/me/kyc", 200, client.get("/customers/me/kyc", headers=CUST).json())
    pan = up(client, "PAN", PAN)
    validate_response(SPEC, "post", "/customers/me/kyc/documents", 201, pan.json())
    validate_response(SPEC, "post", "/customers/me/kyc/documents", 422, up(client, "PAN", PAN, filename="x.exe").json())
    masked = up(client, "AADHAAR", AADHAAR.replace("4987 1234 5679", "XXXX XXXX 5679")).json()
    validate_response(SPEC, "get", "/customers/me/kyc", 200, client.get("/customers/me/kyc", headers=CUST).json())
    admin = auth_header("ADMIN")
    cases = client.get("/kyc?needs_review=true", headers=admin)
    validate_response(SPEC, "get", "/kyc", 200, cases.json())
    validate_response(SPEC, "get", "/kyc", 403, client.get("/kyc", headers=CUST).json())
    customer_id = cases.json()[0]["customer_id"]
    validate_response(SPEC, "get", "/kyc/{customer_id}", 200, client.get(f"/kyc/{customer_id}", headers=admin).json())
    decided = client.post(
        f"/kyc/{customer_id}/documents/{masked['id']}/decision",
        headers=admin,
        json={"decision": "APPROVE", "reason": "Original Aadhaar seen at branch"},
    )
    validate_response(SPEC, "post", "/kyc/{customer_id}/documents/{document_id}/decision", 200, decided.json())
    again = client.post(
        f"/kyc/{customer_id}/documents/{masked['id']}/decision",
        headers=admin,
        json={"decision": "APPROVE", "reason": "Original Aadhaar seen at branch"},
    )
    validate_response(SPEC, "post", "/kyc/{customer_id}/documents/{document_id}/decision", 409, again.json())
