from datetime import datetime

from sqlalchemy import JSON, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("idx_conversations_user_updated", "user_id", "updated_at", "id"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("users.id", ondelete="CASCADE", name="fk_conversations_user"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False, default="新对话")
    last_model: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        mysql.DATETIME(fsp=3), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        mysql.DATETIME(fsp=3), nullable=False, default=utcnow, onupdate=utcnow
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", passive_deletes=True
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index(
            "uk_messages_request",
            "conversation_id",
            "request_id",
            "role",
            unique=True,
        ),
        Index("idx_messages_conversation_id", "conversation_id", "id"),
        Index("idx_messages_status_updated", "status", "updated_at"),
        {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"},
    )

    id: Mapped[int] = mapped_column(mysql.BIGINT(unsigned=True), primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        mysql.BIGINT(unsigned=True),
        ForeignKey("conversations.id", ondelete="CASCADE", name="fk_messages_conversation"),
        nullable=False,
    )
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(
        Enum("user", "assistant", name="message_role"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text().with_variant(mysql.MEDIUMTEXT(), "mysql"), nullable=False)
    reasoning_content: Mapped[str | None] = mapped_column(
        Text().with_variant(mysql.MEDIUMTEXT(), "mysql"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        Enum("streaming", "completed", "stopped", "failed", name="message_status"),
        nullable=False,
        default="completed",
    )
    model: Mapped[str | None] = mapped_column(String(16), nullable=True)
    thinking_enabled: Mapped[bool] = mapped_column(nullable=False, default=False)
    web_search_enabled: Mapped[bool] = mapped_column(nullable=False, default=False)
    sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(mysql.INTEGER(unsigned=True), nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(mysql.INTEGER(unsigned=True), nullable=True)
    reasoning_tokens: Mapped[int | None] = mapped_column(mysql.INTEGER(unsigned=True), nullable=True)
    finish_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        mysql.DATETIME(fsp=3), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        mysql.DATETIME(fsp=3), nullable=False, default=utcnow, onupdate=utcnow
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")

    @property
    def usage(self) -> dict | None:
        if (
            self.prompt_tokens is None
            and self.completion_tokens is None
            and self.reasoning_tokens is None
        ):
            return None
        return {
            "prompt_tokens": self.prompt_tokens or 0,
            "completion_tokens": self.completion_tokens or 0,
            "reasoning_tokens": self.reasoning_tokens or 0,
            "total_tokens": (self.prompt_tokens or 0) + (self.completion_tokens or 0),
        }
