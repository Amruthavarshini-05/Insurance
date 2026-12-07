from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DocType = Literal[
    "QUOTE",
    "APPROVAL_NOTICE",
    "REJECTION_NOTICE",
    "PAYMENT_RECEIPT",
    "POLICY_SCHEDULE",
    "PRODUCT_TERMS",
    "POLICY_WORDING",
    "CLAIM_DECISION",
]
ProductCode = Literal["TERM_LIFE", "HEALTH", "MOTOR"]


class DocumentSummary(BaseModel):
    id: str
    doc_type: DocType
    title: str
    visibility: Literal["PRIVATE", "PUBLIC"]
    product_code: str
    policy_number: str | None
    version: int
    source_file: str | None
    size_bytes: int
    created_at: datetime


class DocumentOut(DocumentSummary):
    metadata: dict
    content_markdown: str
    storage: dict


class ChunkOut(BaseModel):
    chunk_id: str
    document_id: str
    seq: int
    doc_type: DocType
    title: str
    section: str
    text: str
    metadata: dict


class SearchResult(ChunkOut):
    score: float
    keyword_score: float
    vector_score: float | None


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_type: DocType | None = None
    policy_number: str | None = Field(default=None, max_length=20)
    product_code: ProductCode | None = None


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    mode: Literal["keyword", "vector", "hybrid"] = "hybrid"
    filters: SearchFilters = SearchFilters()


class SearchResponse(BaseModel):
    query: str
    mode: str
    embedding_model: str
    results: list[SearchResult]
