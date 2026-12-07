import pytest
from insurance_common.auth import decode_token, issue_token

from .conftest import login, register


def test_ac_auth_01_register_customer(client, bus):
    r = register(client)
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "CUSTOMER"
    assert "password" not in body and "password_hash" not in body
    assert any(e.type == "user.registered" and e.data["email"] == "asha@example.com" for e in bus.published)


def test_ac_auth_02_duplicate_email_case_insensitive(client):
    register(client)
    assert register(client, email="ASHA@example.com").status_code == 409


@pytest.mark.parametrize("password", ["short1", "onlyletterslong", "1234567890123"])
def test_ac_auth_03_weak_password_rejected(client, password):
    assert register(client, password=password).status_code == 422


def test_register_rejects_unknown_fields(client):
    r = client.post(
        "/auth/register",
        json={"email": "a@example.com", "password": "Secret12345", "full_name": "A B", "role": "ADMIN"},
    )
    assert r.status_code == 422  # cannot self-assign a role


def test_ac_auth_04_login_returns_valid_jwt(client):
    user = register(client).json()
    r = login(client)
    assert r.status_code == 200
    principal = decode_token(r.json()["access_token"])
    assert principal.sub == user["id"] and principal.role == "CUSTOMER"


def test_ac_auth_05_wrong_password_and_unknown_user_same_message(client):
    register(client)
    a = login(client, password="WrongPass123")
    b = login(client, email="nobody@example.com")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_ac_auth_06_lockout_after_five_failures(client):
    register(client)
    for _ in range(5):
        assert login(client, password="WrongPass123").status_code == 401
    assert login(client).status_code == 423


def test_ac_auth_07_me(client):
    register(client)
    token = login(client).json()["access_token"]
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json()["email"] == "asha@example.com"
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_ac_auth_08_admin_creates_underwriter_customer_cannot(client):
    admin_token = login(client, "admin@example.com", "AdminPass123").json()["access_token"]
    payload = {"email": "uw@example.com", "password": "Underwrite123", "full_name": "Uma Writer", "role": "UNDERWRITER"}
    r = client.post("/auth/users", json=payload, headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 201 and r.json()["role"] == "UNDERWRITER"
    register(client)
    cust_token = login(client).json()["access_token"]
    payload["email"] = "uw2@example.com"
    r = client.post("/auth/users", json=payload, headers={"Authorization": f"Bearer {cust_token}"})
    assert r.status_code == 403


def test_ac_auth_09_bootstrap_admin(client):
    r = login(client, "admin@example.com", "AdminPass123")
    assert r.status_code == 200 and r.json()["role"] == "ADMIN"


def test_ac_auth_10_weak_secret_refused(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "too-short")
    with pytest.raises(RuntimeError):
        issue_token("x", "CUSTOMER")
