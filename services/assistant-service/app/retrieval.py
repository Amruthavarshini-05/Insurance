"""Calls document-service with the CALLER's token, so the data owner enforces who may see what (BR-RAG5)."""

import httpx
from fastapi import HTTPException


class DocumentRetriever:
    def __init__(self, base_url: str, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def search(self, query: str, user_token: str, filters: dict, top_k: int, request_id: str | None = None):
        headers = {"Authorization": f"Bearer {user_token}"}
        if request_id:
            headers["x-request-id"] = request_id
        body = {
            "query": query[:1000],
            "top_k": top_k,
            "mode": "hybrid",
            "filters": {k: v for k, v in filters.items() if v},
        }
        try:
            r = httpx.post(f"{self.base_url}/rag/search", json=body, headers=headers, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Document search is unavailable") from exc
        if r.status_code == 401:
            raise HTTPException(401, "Invalid or expired token")
        if r.status_code == 422:
            raise HTTPException(422, r.json().get("detail", "Invalid search"))
        if r.status_code != 200:
            raise HTTPException(503, "Document search is unavailable")
        return r.json()["results"]
