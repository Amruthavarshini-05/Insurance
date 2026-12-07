import pytest
from insurance_common.contract import assert_app_matches_spec, validate_response
from insurance_common.testing import spec_path

from .conftest import ADMIN, USER1, ask

SPEC = spec_path("assistant-service")
pytestmark = pytest.mark.contract


def test_routes_match_openapi(client):
    assert_app_matches_spec(client.app, SPEC)


def test_responses_match_openapi(client, retriever):
    answer = ask(client).json()
    validate_response(SPEC, "post", "/assistant/ask", 200, answer)
    validate_response(
        SPEC, "get", "/assistant/conversations", 200, client.get("/assistant/conversations", headers=USER1).json()
    )
    validate_response(
        SPEC,
        "get",
        "/assistant/conversations/{conversation_id}",
        200,
        client.get(f"/assistant/conversations/{answer['conversation_id']}", headers=USER1).json(),
    )
    fb = client.post("/assistant/feedback", headers=USER1, json={"message_id": answer["message_id"], "rating": "UP"})
    validate_response(SPEC, "post", "/assistant/feedback", 201, fb.json())
    validate_response(SPEC, "get", "/assistant/feedback", 200, client.get("/assistant/feedback", headers=ADMIN).json())
    retriever.by_user["user-1"] = []
    validate_response(SPEC, "post", "/assistant/ask", 200, ask(client, "Unknown topic here").json())
    validate_response(SPEC, "post", "/assistant/ask", 422, ask(client, "x").json())
