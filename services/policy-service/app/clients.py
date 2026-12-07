"""Upstream clients. Injected into create_app so tests can replace them with fakes."""

from urllib.parse import quote

from fastapi import HTTPException
from insurance_common.http import ServiceClient

CALLER = "policy-service"


class CustomerClient:
    def __init__(self, base_url: str):
        self.http = ServiceClient(base_url, CALLER)

    def get_by_user(self, user_id: str, request_id: str | None = None) -> dict | None:
        r = self.http.request("GET", f"/internal/customers/by-user/{quote(user_id, safe='')}", request_id=request_id)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise HTTPException(503, "customer-service unavailable")
        return r.json()


class PremiumClient:
    def __init__(self, base_url: str):
        self.http = ServiceClient(base_url, CALLER)

    def calculate(self, payload: dict, request_id: str | None = None) -> dict:
        r = self.http.request("POST", "/premium/calculate", json=payload, request_id=request_id)
        if r.status_code == 422:
            raise HTTPException(422, r.json().get("detail", "Invalid quote request"))
        if r.status_code != 200:
            raise HTTPException(503, "premium-service unavailable")
        return r.json()
