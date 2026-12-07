import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import spec_path

from .conftest import login, register

SPEC = spec_path("auth-service")
pytestmark = pytest.mark.contract


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client):
    r = register(client)
    validate_response(SPEC, "post", "/auth/register", 201, r.json())
    r = login(client)
    validate_response(SPEC, "post", "/auth/login", 200, r.json())
    token = r.json()["access_token"]
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    validate_response(SPEC, "get", "/auth/me", 200, r.json())
    r = register(client)
    validate_response(SPEC, "post", "/auth/register", 409, r.json())
