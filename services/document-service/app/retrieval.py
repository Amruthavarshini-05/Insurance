"""Retrieval: keyword (BM25), vector (cosine on normalised embeddings) and hybrid (Reciprocal Rank Fusion).
Callers pass only candidates the user may see (access filter BEFORE ranking, BR-D3)."""

import math
import re
from collections import Counter
from dataclasses import dataclass

from .embeddings import dot

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "of",
    "to",
    "for",
    "and",
    "or",
    "in",
    "on",
    "my",
    "me",
    "i",
    "what",
    "when",
    "how",
    "do",
    "does",
    "it",
    "this",
    "that",
    "with",
    "be",
    "by",
    "at",
    "as",
    "your",
    "you",
    "will",
    "can",
    "am",
    "was",
    "which",
    "who",
    "there",
    "any",
    "much",
    "many",
}
RRF_K = 60
POOL = 30


_SUFFIXES = ("ations", "ation", "ions", "ion", "ings", "ing", "ies", "ied", "ed", "es", "s")


def stem(token: str) -> str:
    """Light suffix stripping so 'rejected', 'rejection' and 'rejects' match ('reject')."""
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)] + ("y" if suffix in ("ies", "ied") else "")
    return token


def tokenize(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP]


class BM25Retriever:
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b

    def rank(self, query: str, docs: list[tuple[str, str]], top_k: int) -> list[tuple[str, float]]:
        q_terms = tokenize(query)
        if not q_terms or not docs:
            return []
        tokenized = [(doc_id, tokenize(text)) for doc_id, text in docs]
        n = len(tokenized)
        avgdl = sum(len(toks) for _, toks in tokenized) / n or 1.0
        df = Counter()
        for _, toks in tokenized:
            df.update(set(toks))
        scores = []
        for doc_id, toks in tokenized:
            tf = Counter(toks)
            score = 0.0
            for term in q_terms:
                if term not in tf:
                    continue
                idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
                freq = tf[term]
                score += idf * freq * (self.k1 + 1) / (freq + self.k1 * (1 - self.b + self.b * len(toks) / avgdl))
            if score > 0:
                scores.append((doc_id, round(score, 4)))
        scores.sort(key=lambda s: s[1], reverse=True)
        return scores[:top_k]


@dataclass
class Hit:
    chunk_id: str
    score: float
    keyword_score: float = 0.0
    vector_score: float | None = None


def vector_rank(query_vec: list[float], candidates: list[tuple[str, list[float]]], top_k: int):
    scored = [(cid, round(dot(query_vec, vec), 4)) for cid, vec in candidates]
    scored.sort(key=lambda s: s[1], reverse=True)
    return scored[:top_k]


def hybrid(query: str, mode: str, candidates: dict, embedder, top_k: int) -> list[Hit]:
    """candidates: chunk_id -> Chunk (already access-filtered)."""
    keyword = (
        BM25Retriever().rank(query, [(cid, c.text) for cid, c in candidates.items()], POOL)
        if mode in ("keyword", "hybrid")
        else []
    )
    vectors = []
    if mode in ("vector", "hybrid"):
        usable = [
            (cid, c.embedding)
            for cid, c in candidates.items()
            if c.embedding is not None and c.embedding_model == embedder.name
        ]
        if usable:
            vectors = vector_rank(embedder.embed([query])[0], usable, POOL)
    kw, vs = dict(keyword), dict(vectors)
    fused: dict[str, float] = {}
    for ranking in (keyword, vectors):
        for rank, (cid, _) in enumerate(ranking):
            fused[cid] = fused.get(cid, 0.0) + 1 / (RRF_K + rank + 1)
    ordered = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
    return [Hit(cid, round(score, 6), kw.get(cid, 0.0), vs.get(cid)) for cid, score in ordered]
