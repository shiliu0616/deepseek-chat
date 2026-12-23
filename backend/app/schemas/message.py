from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel, UtcDateTime


class SourceOut(BaseModel):
    index: int
    title: str
    url: str
    snippet: str


class UsageOut(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    total_tokens: int


class MessageOut(ORMModel):
    id: int
    conversation_id: int
    request_id: str
    role: str
    content: str
    reasoning_content: str | None
    status: str
    model: str | None
    thinking_enabled: bool
    web_search_enabled: bool
    sources: list[SourceOut] | None
    usage: UsageOut | None
    finish_reason: str | None
    error_message: str | None
    created_at: UtcDateTime
    updated_at: UtcDateTime


class MessageListOut(BaseModel):
    items: list[MessageOut]
    has_more: bool
    next_before_id: int | None


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1)
    model: Literal["flash", "v4pro"] = "flash"
    thinking: bool = False
    web_search: bool = False
    client_request_id: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("消息内容不能为空")
        if len(value) > 16000:
            raise ValueError("消息内容不能超过 16000 个字符")
        return value
