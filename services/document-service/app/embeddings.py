"""Embedding providers behind one interface. Vectors are L2-normalised so cosine similarity = dot product.

EMBEDDINGS=local  fastembed + BAAI/bge-small-en-v1.5 (384 dims, runs in the container, data stays private) [default]
EMBEDDINGS=azure  an Azure AI Foundry / Azure OpenAI embeddings deployment (OpenAI-compatible /embeddings)
EMBEDDINGS=hash   deterministic feature hashing: lexical only, for tests and offline dev
gpt-oss-20b is a chat model and cannot produce embeddings, so a separate embedding model is always needed."""

from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Protocol

import httpx

_TOKEN = re.compile(r"[a-z0-9]+")


def normalise(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedder:
    def __init__(self, dim: int = 512):
        self.dim = dim
        self.name = f"hash-{dim}"

    def embed(self, texts):
        out = []
        for text in texts:
            tokens = _TOKEN.findall(text.lower())
            features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:], strict=False)]
            v = [0.0] * self.dim
            for f in features:
                h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "big")
                v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            out.append(normalise(v))
        return out


class LocalEmbedder:
    def __init__(self, model: str = "BAAI/bge-small-en-v1.5"):
        from fastembed import TextEmbedding

        cache = os.getenv("FASTEMBED_CACHE_PATH")
        self.model = TextEmbedding(model, cache_dir=cache) if cache else TextEmbedding(model)
        self.name = f"fastembed:{model}"

    def embed(self, texts):
        return [normalise(v.tolist()) for v in self.model.embed(texts, batch_size=32)]


class AzureEmbedder:
    """OpenAI-compatible embeddings endpoint on Azure (paste the deployment's Target URI)."""

    def __init__(self, endpoint: str, api_key: str, model: str, auth: str = "api-key"):
        self.url = endpoint if endpoint.rstrip("/").endswith("/embeddings") else endpoint.rstrip("/") + "/embeddings"
        self.api_key, self.model, self.auth = api_key, model, auth
        self.name = f"azure:{model}"

    def embed(self, texts):
        headers = {"Content-Type": "application/json"}
        headers.update(
            {"Authorization": f"Bearer {self.api_key}"} if self.auth == "bearer" else {"api-key": self.api_key}
        )
        r = httpx.post(self.url, json={"input": texts, "model": self.model}, headers=headers, timeout=30)
        r.raise_for_status()
        data = sorted(r.json()["data"], key=lambda d: d["index"])
        return [normalise(d["embedding"]) for d in data]


def build_embedder() -> Embedder:
    kind = os.getenv("EMBEDDINGS", "local")
    if kind == "local":
        return LocalEmbedder(os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"))
    if kind == "hash":
        return HashEmbedder()
    if kind == "azure":
        return AzureEmbedder(
            endpoint=os.environ["AZURE_EMBEDDINGS_ENDPOINT"],
            api_key=os.environ["AZURE_EMBEDDINGS_API_KEY"],
            model=os.getenv("AZURE_EMBEDDINGS_MODEL", "text-embedding-3-small"),
            auth=os.getenv("AZURE_EMBEDDINGS_AUTH", "api-key"),
        )
    raise RuntimeError(f"Unknown EMBEDDINGS={kind!r}; use local, azure or hash")
