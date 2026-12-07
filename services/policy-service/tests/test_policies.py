import re
from datetime import date, timedelta

from insurance_common.events import Event
from insurance_common.timeutil import business_today

from app.service import add_years

from .conftest import ADMIN, CUST, CUST2, decide, make_policy, make_quote

APPLY = {"nominee_name": "Ravi Test", "nominee_relationship": "SPOUSE", "declarations_accepted": True}


def test_ac_pol_04_apply(client, bus):
    p = make_policy(client)
    assert p["status"] == "PENDING_REVIEW"
    assert re.fullmatch(r"POL-\d{4}-[0-9A-F]{8}", p["policy_number"])
    assert p["annual_premium"] == "2000.00"
    assert client.get(f"/quotes/{p['quote_id']}", headers=CUST).json()["status"] == "CONVERTED"
    assert bus.published[-1].type == "policy.submitted"


def test_ac_pol_05_apply_guards(client):
    q = make_quote(client)
    assert client.post("/policies", json={**APPLY, "quote_id": q["id"]}, headers=CUST2).status_code == 404
    assert (
        client.post(
            "/policies", json={**APPLY, "quote_id": q["id"], "declarations_accepted": False}, headers=CUST
        ).status_code
        == 422
    )
    assert client.post("/policies", json={**APPLY, "quote_id": q["id"]}, headers=CUST).status_code == 201
    assert client.post("/policies", json={**APPLY, "quote_id": q["id"]}, headers=CUST).status_code == 409


def test_ac_pol_05_expired_quote(client):
    from sqlalchemy import update

    from app.models import Quote

    q = make_quote(client)
    with client.app.state.database.session() as s:  # simulate 30 days passing
        s.execute(update(Quote).where(Quote.id == q["id"]).values(valid_until=business_today() - timedelta(days=1)))
        s.commit()
    assert client.get(f"/quotes/{q['id']}", headers=CUST).json()["status"] == "EXPIRED"
    r = client.post("/policies", json={**APPLY, "quote_id": q["id"]}, headers=CUST)
    assert r.status_code == 409


def test_ac_pol_06_policy_visibility_and_filter(client):
    p1 = make_policy(client)
    make_policy(client, CUST2)
    decide(client, p1["id"])
    assert len(client.get("/policies", headers=CUST).json()) == 1
    assert len(client.get("/policies", headers=ADMIN).json()) == 2
    pending = client.get("/policies", params={"status": "PENDING_REVIEW"}, headers=ADMIN).json()
    assert len(pending) == 1 and pending[0]["customer_user_id"] == "user-2"
    assert client.get(f"/policies/{p1['id']}", headers=CUST2).status_code == 404


def test_ac_pol_07_approve_once(client, bus):
    p = make_policy(client)
    r = decide(client, p["id"])
    assert r.status_code == 200 and r.json()["status"] == "APPROVED" and r.json()["decided_by"] == "admin-1"
    assert bus.published[-1].type == "policy.approved"
    assert decide(client, p["id"]).status_code == 409


def test_ac_pol_08_reject_requires_reason(client, bus):
    p = make_policy(client)
    assert decide(client, p["id"], "REJECT", "too short").status_code == 422
    r = decide(client, p["id"], "REJECT", "Medical disclosure incomplete")
    assert r.status_code == 200 and r.json()["status"] == "REJECTED"
    assert bus.published[-1].type == "policy.rejected"
    assert bus.published[-1].data["reason"] == "Medical disclosure incomplete"


def test_ac_pol_09_activation_on_payment(client, bus):
    p = make_policy(client)
    decide(client, p["id"])
    event = Event(
        type="payment.succeeded",
        producer="payment-service",
        data={"payment_id": "pay-1", "policy_id": p["id"], "amount": "2000.00"},
    )
    bus.deliver(event)
    active = client.get(f"/policies/{p['id']}", headers=CUST).json()
    today = business_today()
    assert active["status"] == "ACTIVE" and active["payment_id"] == "pay-1"
    assert active["start_date"] == today.isoformat()
    assert active["end_date"] == (add_years(today, 20) - timedelta(days=1)).isoformat()
    assert bus.published[-1].type == "policy.activated"
    count = len(bus.published)
    bus.deliver(event)  # duplicate delivery is a no-op
    assert len(bus.published) == count


def test_payment_for_unapproved_policy_ignored(client, bus):
    p = make_policy(client)
    bus.deliver(Event(type="payment.succeeded", producer="x", data={"payment_id": "p", "policy_id": p["id"]}))
    assert client.get(f"/policies/{p['id']}", headers=CUST).json()["status"] == "PENDING_REVIEW"


def test_ac_pol_10_customer_cannot_decide(client):
    p = make_policy(client)
    assert decide(client, p["id"], headers=CUST).status_code == 403


def test_ac_pol_11_history(client):
    p = make_policy(client)
    decide(client, p["id"])
    hist = client.get(f"/policies/{p['id']}/history", headers=CUST).json()
    assert [(h["from_status"], h["to_status"]) for h in hist] == [
        (None, "PENDING_REVIEW"),
        ("PENDING_REVIEW", "APPROVED"),
    ]
    assert hist[1]["actor"] == "admin-1"


def test_add_years_leap_day():
    assert add_years(date(2028, 2, 29), 1) == date(2029, 2, 28)


def test_br_k1_kyc_must_be_verified_before_applying(client, customers):
    q = make_quote(client)
    for status, words in [
        ("NOT_STARTED", "Complete KYC"),
        ("PENDING", "still being checked"),
        ("REJECTED", "not verified"),
    ]:
        customers.profiles["user-1"] = {**customers.profiles["user-1"], "kyc_status": status}
        r = client.post("/policies", json={**APPLY, "quote_id": q["id"]}, headers=CUST)
        assert r.status_code == 409 and words in r.json()["detail"]
    customers.profiles["user-1"] = {**customers.profiles["user-1"], "kyc_status": "VERIFIED"}
    assert client.post("/policies", json={**APPLY, "quote_id": q["id"]}, headers=CUST).status_code == 201
