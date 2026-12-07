from insurance_common.events import Event

from .conftest import ADMIN, UW


def ev(type_, **data):
    return Event(type=type_, producer="test", data=data)


def test_ac_adm_06_event_log_and_summary(client, bus):
    events = [
        ev("user.registered", user_id="u1"),
        ev("quote.created", product_code="HEALTH"),
        ev("quote.created", product_code="TERM_LIFE"),
        ev("policy.submitted", product_code="HEALTH"),
        ev("policy.submitted", product_code="TERM_LIFE"),
        ev("policy.approved", product_code="HEALTH"),
        ev("policy.rejected", product_code="TERM_LIFE"),
        ev("payment.failed", product_code="HEALTH", amount="9000.00"),
        ev("payment.succeeded", product_code="HEALTH", amount="9000.00"),
        ev("policy.activated", product_code="HEALTH"),
    ]
    for e in events:
        bus.deliver(e)
    bus.deliver(events[-2])  # duplicate is ignored
    s = client.get("/admin/reports/summary", headers=UW).json()
    assert s["quotes_created"] == 2 and s["policies_submitted"] == 2
    assert s["policies_approved"] == 1 and s["policies_rejected"] == 1 and s["approval_rate"] == 0.5
    assert s["payments_succeeded"] == 1 and s["payments_failed"] == 1 and s["premium_collected"] == "9000.00"
    assert s["by_product"]["HEALTH"] == {
        "quotes": 1,
        "policies_submitted": 1,
        "policies_active": 1,
        "premium_collected": "9000.00",
    }


def test_ac_adm_07_events_view(client, bus):
    bus.deliver(ev("quote.created", product_code="HEALTH"))
    bus.deliver(ev("user.registered", user_id="u1"))
    r = client.get("/admin/events", headers=ADMIN, params={"type": "quote.created"})
    assert r.status_code == 200 and [e["type"] for e in r.json()] == ["quote.created"]
    assert client.get("/admin/events", headers=UW).status_code == 403


def test_claim_stats(client, bus):
    for e in [
        ev("claim.submitted", claim_id="c1"),
        ev("claim.ready_for_review", claim_id="c1"),
        ev("claim.approved", claim_id="c1", approved_amount="38000.00"),
        ev("claim.submitted", claim_id="c2"),
        ev("claim.action_required", claim_id="c2"),
        ev("claim.submitted", claim_id="c3"),
        ev("claim.ready_for_review", claim_id="c3"),
        ev("claim.submitted", claim_id="c4"),
        ev("claim.ready_for_review", claim_id="c4"),
        ev("claim.rejected", claim_id="c4"),
    ]:
        bus.deliver(e)
    claims = client.get("/admin/reports/summary", headers=UW).json()["claims"]
    assert claims == {
        "submitted": 4,
        "awaiting_officer": 1,
        "awaiting_customer": 1,
        "approved": 1,
        "rejected": 1,
        "amount_approved": "38000.00",
    }
