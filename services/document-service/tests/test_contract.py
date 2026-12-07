import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import auth_header, spec_path

from .conftest import quote_event

SPEC = spec_path("document-service")
pytestmark = pytest.mark.contract
USER = auth_header("CUSTOMER", "user-1")


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client, bus):
    bus.deliver(quote_event())
    listing = client.get("/documents", headers=USER).json()
    validate_response(SPEC, "get", "/documents", 200, listing)
    doc_id = listing[0]["id"]
    validate_response(
        SPEC, "get", "/documents/{document_id}", 200, client.get(f"/documents/{doc_id}", headers=USER).json()
    )
    validate_response(
        SPEC,
        "get",
        "/documents/{document_id}/chunks",
        200,
        client.get(f"/documents/{doc_id}/chunks", headers=USER).json(),
    )
    validate_response(
        SPEC,
        "post",
        "/rag/search",
        200,
        client.post("/rag/search", headers=USER, json={"query": "premium breakdown"}).json(),
    )
    validate_response(SPEC, "get", "/rag/chunks", 200, client.get("/rag/chunks", headers=auth_header("ADMIN")).json())
