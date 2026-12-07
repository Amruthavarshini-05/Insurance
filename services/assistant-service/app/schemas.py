from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AskFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_number: str | None = Field(default=None, max_length=20)
    product_code: Literal["TERM_LIFE", "HEALTH", "MOTOR"] | None = None
    doc_type: str | None = Field(default=None, max_length=24)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=3, max_length=1000)
    conversation_id: str | None = Field(default=None, max_length=32)
    filters: AskFilters = AskFilters()


class Citation(BaseModel):
    n: int
    document_id: str
    chunk_id: str
    title: str
    section: str
    doc_type: str


class AskResponse(BaseModel):
    conversation_id: str
    message_id: str
    answer: str
    citations: list[Citation]
    grounded: bool
    model: str | None
    latency_ms: int


class ConversationSummary(BaseModel):
    id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[Citation]
    grounded: bool | None
    created_at: datetime


class ConversationOut(ConversationSummary):
    messages: list[MessageOut]


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(max_length=32)
    rating: Literal["UP", "DOWN"]
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    message_id: str
    rating: Literal["UP", "DOWN"]
    comment: str | None
    created_at: datetime


class FeedbackReview(FeedbackOut):
    user_id: str
    question: str
    answer: str
    grounded: bool | None
    model: str | None
