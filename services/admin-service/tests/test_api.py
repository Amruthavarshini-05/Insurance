import pytest

from .conftest import ADMIN, CUST, UW


def test_ac_adm_01_pending(client):
    r = client.get("/admin/policies/pending", headers=UW)
    assert r.status_code == 200 and r.json()[0]["policy_number"] == "POL-2026-1A2B3C4D"
    assert client.get("/admin/policies/pending", headers=CUST).status_code == 403


def test_ac_adm_02_approve_records_review(client, policies, monkeypatch):
    audited = []
    monkeypatch.setattr("app.api.audit", lambda action, **kw: audited.append((action, kw)))
    r = client.post("/admin/policies/pol-1/review", headers=UW, json={"decision": "APPROVE"})
    assert r.status_code == 200
    assert r.json()["resulting_status"] == "APPROVED" and r.json()["reviewer_user_id"] == "uw-1"
    assert policies.decisions == [("pol-1", "APPROVE", None, "uw-1")]
    assert audited[0][0] == "policy.review" and audited[0][1]["actor"] == "uw-1"
    assert len(client.get("/admin/reviews", headers=ADMIN).json()) == 1


def test_ac_adm_03_reject_reason_checked_locally(client, policies):
    r = client.post("/admin/policies/pol-1/review", headers=ADMIN, json={"decision": "REJECT", "reason": "no"})
    assert r.status_code == 422 and policies.decisions == []
    r = client.post(
        "/admin/policies/pol-1/review", headers=ADMIN, json={"decision": "REJECT", "reason": "Income proof missing"}
    )
    assert r.status_code == 200 and r.json()["resulting_status"] == "REJECTED"


def test_ac_adm_04_upstream_errors_pass_through(client):
    assert client.post("/admin/policies/nope/review", headers=ADMIN, json={"decision": "APPROVE"}).status_code == 404
    client.post("/admin/policies/pol-1/review", headers=ADMIN, json={"decision": "APPROVE"})
    assert client.post("/admin/policies/pol-1/review", headers=ADMIN, json={"decision": "APPROVE"}).status_code == 409
    assert len(client.get("/admin/reviews", headers=ADMIN).json()) == 1


@pytest.mark.parametrize(
    "audience,recipient,expected", [("ALL_CUSTOMERS", None, 201), ("USER", "user-1", 201), ("USER", None, 422)]
)
def test_ac_adm_05_campaigns(client, notifications, audience, recipient, expected):
    payload = {
        "audience": audience,
        "recipient_user_id": recipient,
        "subject": "Diwali offer",
        "body": "Renew early and save.",
        "channels": ["IN_APP", "EMAIL", "EMAIL"],
    }
    r = client.post("/admin/notifications", headers=ADMIN, json=payload)
    assert r.status_code == expected
    if expected == 201:
        assert r.json()["channels"] == ["IN_APP", "EMAIL"]
        assert notifications.sent[-1]["sent_by"] == "admin-1"
        assert len(client.get("/admin/notifications", headers=ADMIN).json()) == 1


def test_ac_adm_05_underwriter_cannot_send(client):
    payload = {"audience": "ALL_CUSTOMERS", "subject": "Hello", "body": "Body", "channels": ["IN_APP"]}
    assert client.post("/admin/notifications", headers=UW, json=payload).status_code == 403
