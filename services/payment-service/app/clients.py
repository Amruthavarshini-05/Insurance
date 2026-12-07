from urllib.parse import quote

from fastapi import HTTPException
from insurance_common.http import ServiceClient


class PolicyClient:
    def __init__(self, base_url: str):
        self.http = ServiceClient(base_url, "payment-service")

    def get(self, policy_id: str, request_id: str | None = None) -> dict | None:
        r = self.http.request("GET", f"/policies/{quote(policy_id, safe='')}", request_id=request_id)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise HTTPException(503, "policy-service unavailable")
        return r.json()
