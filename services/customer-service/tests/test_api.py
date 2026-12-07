from datetime import date

import pytest
from insurance_common.testing import auth_header

from .conftest import VALID

CUST = auth_header("CUSTOMER", "user-1", "asha@example.com")


def test_ac_cus_01_create_profile(client, bus):
    r = client.post("/customers/me", json=VALID, headers=CUST)
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "asha@example.com" and body["user_id"] == "user-1"
    assert body["age"] >= 18
    assert bus.published[-1].type == "customer.created"


def test_ac_cus_02_duplicate_profile(client):
    client.post("/customers/me", json=VALID, headers=CUST)
    assert client.post("/customers/me", json=VALID, headers=CUST).status_code == 409


@pytest.mark.parametrize("years", [10, 90])
def test_ac_cus_03_age_bounds(client, years):
    dob = date(date.today().year - years, 1, 1).isoformat()
    assert client.post("/customers/me", json={**VALID, "date_of_birth": dob}, headers=CUST).status_code == 422


@pytest.mark.parametrize("field,value", [("phone", "98765"), ("postal_code", "01234"), ("occupation_class", "X")])
def test_ac_cus_04_field_validation(client, field, value):
    assert client.post("/customers/me", json={**VALID, field: value}, headers=CUST).status_code == 422


def test_ac_cus_05_update_and_dob_immutable(client, bus):
    client.post("/customers/me", json=VALID, headers=CUST)
    update = {k: v for k, v in VALID.items() if k != "date_of_birth"}
    assert client.put("/customers/me", json=VALID, headers=CUST).status_code == 422
    r = client.put("/customers/me", json={**update, "smoker": True}, headers=CUST)
    assert r.status_code == 200 and r.json()["smoker"] is True
    assert bus.published[-1].type == "customer.updated" and bus.published[-1].data["fields"] == ["smoker"]


def test_get_profile_404_then_200(client):
    assert client.get("/customers/me", headers=CUST).status_code == 404
    client.post("/customers/me", json=VALID, headers=CUST)
    assert client.get("/customers/me", headers=CUST).status_code == 200


def test_ac_cus_06_list_requires_staff(client):
    client.post("/customers/me", json=VALID, headers=CUST)
    assert client.get("/customers", headers=CUST).status_code == 403
    r = client.get("/customers", headers=auth_header("ADMIN", "admin-1"))
    assert r.status_code == 200 and len(r.json()) == 1


def test_ac_cus_07_internal_lookup(client):
    client.post("/customers/me", json=VALID, headers=CUST)
    assert client.get("/internal/customers/by-user/user-1", headers=CUST).status_code == 403
    r = client.get("/internal/customers/by-user/user-1", headers=auth_header("SERVICE", "service:policy"))
    assert r.status_code == 200 and r.json()["occupation_class"] == "LOW"
    assert client.get("/internal/customers/by-user/nobody", headers=auth_header("SERVICE")).status_code == 404


def test_customer_cannot_spoof_user_id(client):
    r = client.post("/customers/me", json={**VALID, "user_id": "someone-else"}, headers=CUST)
    assert r.status_code == 422
