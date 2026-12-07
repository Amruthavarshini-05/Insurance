import httpx


class CatalogClient:
    """Reads the public product catalog from premium-service."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def products(self) -> list[dict]:
        r = httpx.get(f"{self.base_url}/premium/products", timeout=5.0)
        r.raise_for_status()
        return r.json()
