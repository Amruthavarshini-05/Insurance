from urllib.parse import quote

from fastapi import HTTPException
from insurance_common.http import ServiceClient

CALLER = "admin-service"


def _raise_for(r, name: str):
    if r.status_code in (404, 409, 422):
        detail = r.json().get("detail", f"{name} rejected the request")
        raise HTTPException(r.status_code, detail)
    if r.status_code >= 400:
        raise HTTPException(503, f"{name} unavailable")


class PolicyClient:
    def __init__(self, base_url: str):
        self.http = ServiceClient(base_url, CALLER)

    def pending(self, request_id=None) -> list[dict]:
        r = self.http.request(
            "GET", "/policies", params={"status": "PENDING_REVIEW", "limit": 200}, request_id=request_id
        )
        _raise_for(r, "policy-service")
        return r.json()

    def decide(self, policy_id: str, decision: str, reason: str | None, decided_by: str, request_id=None) -> dict:
        r = self.http.request(
            "POST",
            f"/internal/policies/{quote(policy_id, safe='')}/decision",
            json={"decision": decision, "reason": reason, "decided_by": decided_by},
            request_id=request_id,
        )
        _raise_for(r, "policy-service")
        return r.json()


class NotificationClient:
    def __init__(self, base_url: str):
        self.http = ServiceClient(base_url, CALLER)

    def send(self, payload: dict, request_id=None) -> dict:
        r = self.http.request("POST", "/notifications", json=payload, request_id=request_id)
        _raise_for(r, "notification-service")
        return r.json()
