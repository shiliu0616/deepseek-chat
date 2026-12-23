from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel, UtcDateTime


def _normalize_title(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("标题不能为空")
    return normalized


class ConversationCreate(BaseModel):
    title: str = Field(default="新对话", min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _normalize_title(value)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=100)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _normalize_title(value)


class ConversationOut(ORMModel):
    id: int
    title: str
    last_model: str | None
    created_at: UtcDateTime
    updated_at: UtcDateTime


class ConversationListOut(BaseModel):
    items: list[ConversationOut]
    next_cursor: str | None
    has_more: bool
