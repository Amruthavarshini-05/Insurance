import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import auth_header, spec_path

SPEC = spec_path("premium-service")
pytestmark = pytest.mark.contract
ADMIN = auth_header("ADMIN")


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client, health_rule_input):
    validate_response(SPEC, "get", "/premium/products", 200, client.get("/premium/products").json())
    r = client.post(
        "/premium/calculate",
        headers=auth_header(),
        json={
            "product_code": "HEALTH",
            "sum_insured": "500000",
            "term_years": 1,
            "age": 30,
            "smoker": False,
            "occupation_class": "LOW",
        },
    )
    validate_response(SPEC, "post", "/premium/calculate", 200, r.json())
    validate_response(SPEC, "get", "/premium/rules", 200, client.get("/premium/rules", headers=ADMIN).json())
    r = client.put("/premium/rules/HEALTH", json=health_rule_input, headers=ADMIN)
    validate_response(SPEC, "put", "/premium/rules/{product_code}", 200, r.json())
    r = client.get("/premium/rules/HEALTH/history", headers=ADMIN)
    validate_response(SPEC, "get", "/premium/rules/{product_code}/history", 200, r.json())
