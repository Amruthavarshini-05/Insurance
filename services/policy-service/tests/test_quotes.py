from datetime import timedelta

from insurance_common.testing import auth_header

from .conftest import ADMIN, CUST, CUST2, QUOTE_REQ, make_quote


def test_ac_pol_01_quote_uses_profile_and_premium(client, bus, premiums):
    q = make_quote(client)
    assert premiums.calls[-1] == {
        "product_code": "TERM_LIFE",
        "sum_insured": "1000000.00",
        "term_years": 20,
        "age": 35,
        "smoker": False,
        "occupation_class": "MEDIUM",
    }
    assert q["total_premium"] == "2000.00" and q["status"] == "ACTIVE" and q["age_at_quote"] == 35
    assert bus.published[-1].type == "quote.created"
    assert bus.published[-1].data["customer_email"] == "asha@example.com"


def test_quote_validity_30_days(client):
    from datetime import datetime

    q = make_quote(client)
    created = datetime.fromisoformat(q["created_at"])
    valid = datetime.fromisoformat(q["valid_until"])
    assert abs((valid - created) - timedelta(days=30)) < timedelta(seconds=5)


def test_ac_pol_02_no_profile(client):
    r = client.post("/quotes", json=QUOTE_REQ, headers=auth_header("CUSTOMER", "user-without-profile"))
    assert r.status_code == 422 and "BR-Q4" in r.json()["detail"]


def test_ac_pol_03_upstream_bounds_error(client):
    r = client.post("/quotes", json={**QUOTE_REQ, "sum_insured": 1000}, headers=CUST)
    assert r.status_code == 422 and "sum_insured" in r.json()["detail"]


def test_ac_pol_06_quote_visibility(client):
    q = make_quote(client)
    make_quote(client, CUST2)
    assert len(client.get("/quotes", headers=CUST).json()) == 1
    assert len(client.get("/quotes", headers=ADMIN).json()) == 2
    assert client.get(f"/quotes/{q['id']}", headers=CUST2).status_code == 404
    assert client.get(f"/quotes/{q['id']}", headers=CUST).status_code == 200


def test_only_customers_create_quotes(client):
    assert client.post("/quotes", json=QUOTE_REQ, headers=ADMIN).status_code == 403
    assert client.post("/quotes", json=QUOTE_REQ).status_code == 401
