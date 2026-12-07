import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import spec_path

from .conftest import ADMIN, CUST, file_claim, ready_claim, upload

SPEC = spec_path("claims-service")
pytestmark = pytest.mark.contract


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client):
    validate_response(SPEC, "get", "/claims/requirements", 200, client.get("/claims/requirements", headers=CUST).json())
    created = file_claim(client)
    validate_response(SPEC, "post", "/claims", 201, created.json())
    validate_response(SPEC, "post", "/claims", 409, file_claim(client).json())
    validate_response(SPEC, "post", "/claims", 422, file_claim(client, policy_id="h2", amount="0").json())
    claim_id = created.json()["id"]
    doc = upload(client, claim_id, "HOSPITAL_BILL")
    validate_response(SPEC, "post", "/claims/{claim_id}/documents", 201, doc.json())
    validate_response(
        SPEC, "post", "/claims/{claim_id}/submit", 409, client.post(f"/claims/{claim_id}/submit", headers=CUST).json()
    )
    validate_response(SPEC, "get", "/claims/{claim_id}", 200, client.get(f"/claims/{claim_id}", headers=CUST).json())

    ready = ready_claim(client, policy_id="h2")
    submitted = client.post(f"/claims/{ready}/submit", headers=CUST)
    validate_response(SPEC, "post", "/claims/{claim_id}/submit", 202, submitted.json())
    validate_response(SPEC, "get", "/claims", 200, client.get("/claims", headers=ADMIN).json())
    validate_response(
        SPEC, "get", "/claims/{claim_id}/review", 200, client.get(f"/claims/{ready}/review", headers=ADMIN).json()
    )
    validate_response(
        SPEC, "get", "/claims/{claim_id}/review", 403, client.get(f"/claims/{ready}/review", headers=CUST).json()
    )
    validate_response(
        SPEC,
        "post",
        "/claims/{claim_id}/revalidate",
        202,
        client.post(f"/claims/{ready}/revalidate", headers=ADMIN).json(),
    )
    decided = client.post(
        f"/claims/{ready}/decision", headers=ADMIN, json={"decision": "APPROVE", "approved_amount": 40000}
    )
    validate_response(SPEC, "post", "/claims/{claim_id}/decision", 200, decided.json())
    validate_response(
        SPEC,
        "post",
        "/claims/{claim_id}/decision",
        409,
        client.post(
            f"/claims/{ready}/decision", headers=ADMIN, json={"decision": "REJECT", "reason": "too late now"}
        ).json(),
    )
