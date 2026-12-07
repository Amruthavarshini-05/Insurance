import pytest
from insurance_common.testing import auth_header
from sqlalchemy import select

from app.models import Calculation

ADMIN = auth_header("ADMIN", "admin-1")
CUST = auth_header("CUSTOMER", "user-1")
REQ = {
    "product_code": "MOTOR",
    "sum_insured": 500000,
    "term_years": 1,
    "age": 30,
    "smoker": False,
    "occupation_class": "LOW",
}


def test_ac_pre_01_public_catalog(client):
    r = client.get("/premium/products")
    assert r.status_code == 200
    codes = {p["product_code"] for p in r.json()}
    assert codes == {"TERM_LIFE", "HEALTH", "MOTOR"}


def test_calculate_requires_auth(client):
    assert client.post("/premium/calculate", json=REQ).status_code == 401


def test_ac_pre_04_calculation_via_api(client):
    r = client.post("/premium/calculate", json=REQ, headers=CUST)
    assert r.status_code == 200
    body = r.json()
    assert body["total_premium"] == "14750.00" and body["rule_version"] == 1
    assert body["breakdown"]["gst_rate"] == "0.18"


def test_ac_pre_05_out_of_bounds_422(client):
    r = client.post("/premium/calculate", json={**REQ, "sum_insured": 10}, headers=CUST)
    assert r.status_code == 422 and "sum_insured" in r.json()["detail"]


def test_ac_pre_07_admin_updates_rule_new_version(client, bus, health_rule_input):
    health_rule_input["base_rate_per_thousand"] = "20.00"
    r = client.put("/premium/rules/HEALTH", json=health_rule_input, headers=ADMIN)
    assert r.status_code == 200 and r.json()["version"] == 2
    assert bus.published[-1].type == "premium.rules.updated"
    hist = client.get("/premium/rules/HEALTH/history", headers=ADMIN).json()
    assert [h["version"] for h in hist] == [2, 1]
    for role in ("UNDERWRITER", "CUSTOMER"):
        assert client.put("/premium/rules/HEALTH", json=health_rule_input, headers=auth_header(role)).status_code == 403


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["age_bands"].append({"min_age": 70, "max_age": 80, "factor": "3"}),  # overlap
        lambda d: d["age_bands"].pop(1),  # gap
        lambda d: d.update(min_sum_insured="20000000"),  # min >= max
        lambda d: d.update(smoker_loading="-0.1"),
        lambda d: d.update(gst_rate="0.9"),
        lambda d: d.update(unexpected="x"),
    ],
)
def test_ac_pre_08_invalid_rules_rejected(client, health_rule_input, mutate):
    mutate(health_rule_input)
    assert client.put("/premium/rules/HEALTH", json=health_rule_input, headers=ADMIN).status_code == 422


def test_ac_pre_09_new_calculations_use_new_version(client, health_rule_input):
    req = {**REQ, "product_code": "HEALTH", "sum_insured": 500000, "age": 30}
    before = client.post("/premium/calculate", json=req, headers=CUST).json()
    health_rule_input["base_rate_per_thousand"] = "20.00"
    client.put("/premium/rules/HEALTH", json=health_rule_input, headers=ADMIN)
    after = client.post("/premium/calculate", json=req, headers=CUST).json()
    assert (before["rule_version"], after["rule_version"]) == (1, 2)
    assert before["total_premium"] == "9000.00" and after["total_premium"] == "10000.00"


def test_calculations_persisted(bus):
    from fastapi.testclient import TestClient
    from insurance_common.db import Database

    from app.main import create_app
    from app.models import Base

    url = "sqlite:///file:premtest?mode=memory&cache=shared&uri=true"
    with TestClient(create_app(url, bus)) as c:
        c.post("/premium/calculate", json=REQ, headers=CUST)
    db = Database(url, Base.metadata)
    with db.session() as s:
        calc = s.scalars(select(Calculation)).first()
        assert calc.inputs["age"] == 30 and calc.breakdown["gst"] == "2250.00" and calc.requested_by == "user-1"
