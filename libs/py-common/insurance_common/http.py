"""Service-to-service HTTP client with a short-lived SERVICE token and timeouts."""

from __future__ import annotations

import httpx
from fastapi import HTTPException

from .auth import service_token


class ServiceClient:
    def __init__(self, base_url: str, caller: str, timeout: float = 5.0):
        self.base_url = base_url.rstrip("/")
        self.caller = caller
        self.timeout = timeout

    def request(self, method: str, path: str, *, json=None, params=None, request_id: str | None = None):
        headers = {"Authorization": f"Bearer {service_token(self.caller)}"}
        if request_id:
            headers["x-request-id"] = request_id
        try:
            resp = httpx.request(
                method, f"{self.base_url}{path}", json=json, params=params, headers=headers, timeout=self.timeout
            )
        except httpx.HTTPError as exc:
            raise HTTPException(503, f"Upstream service unavailable: {self.base_url}") from exc
        return resp
