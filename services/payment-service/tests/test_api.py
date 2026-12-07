from .conftest import ADMIN, CUST, CUST2, pay


def test_ac_pay_01_success(client, bus):
    r = pay(client)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "SUCCEEDED" and body["amount"] == "2000.00" and body["provider_ref"].startswith("psp_")
    assert bus.published[-1].type == "payment.succeeded"
    assert bus.published[-1].data["policy_id"] == "p1"


def test_ac_pay_02_declined_then_retry(client, bus):
    r = pay(client, token="tok_fail_card")
    assert r.status_code == 201 and r.json()["status"] == "FAILED" and r.json()["failure_reason"]
    assert bus.published[-1].type == "payment.failed"
    r = pay(client, key="key-00000002")
    assert r.json()["status"] == "SUCCEEDED"


def test_ac_pay_03_idempotent_replay(client, bus):
    first = pay(client).json()
    count = len(bus.published)
    r = pay(client)
    assert r.status_code == 200 and r.json()["id"] == first["id"]
    assert len(bus.published) == count


def test_ac_pay_04_key_rules(client):
    assert pay(client, key=None).status_code == 422
    pay(client)
    assert pay(client, policy_id="p4").status_code == 409  # same key, different policy


def test_ac_pay_05_policy_guards(client):
    assert pay(client, policy_id="nope").status_code == 404
    assert pay(client, policy_id="p3").status_code == 404  # someone else's policy
    assert pay(client, policy_id="p2").status_code == 409  # not approved
    pay(client)
    assert pay(client, key="key-00000009").status_code == 409  # already paid


def test_ac_pay_06_no_amount_or_card_data(client):
    assert pay(client, amount="1.00").status_code == 422
    assert pay(client, card_number="4111111111111111").status_code == 422  # secret-scan: allow (test PAN)
    assert pay(client, token="4111111111111111").status_code == 422  # secret-scan: allow (test PAN)


def test_ac_pay_07_visibility(client):
    mine = pay(client).json()
    assert len(client.get("/payments", headers=CUST).json()) == 1
    assert client.get("/payments", headers=CUST2).json() == []
    assert client.get(f"/payments/{mine['id']}", headers=CUST2).status_code == 404
    assert client.get(f"/payments/{mine['id']}", headers=ADMIN).status_code == 200


def test_only_customers_pay(client):
    assert pay(client, headers=ADMIN).status_code == 403
