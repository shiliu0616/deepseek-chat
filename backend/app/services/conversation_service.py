from __future__ import annotations

import base64
import json
from datetime import datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.base import utcnow
from app.models.conversation import Conversation, Message
from app.schemas.conversation import (
    ConversationCreate,
    ConversationListOut,
    ConversationOut,
    ConversationUpdate,
)
from app.schemas.message import MessageListOut, MessageOut
from app.services.chat_runtime import cancel_conversation


def _encode_cursor(conversation: Conversation) -> str:
    payload = {"t": conversation.updated_at.isoformat(timespec="milliseconds"), "id": conversation.id}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        return datetime.fromisoformat(payload["t"]), int(payload["id"])
    except Exception:
        raise AppError(400, "BAD_REQUEST", "无效的分页游标")


async def get_owned_conversation(
    db: AsyncSession, conversation_id: int, user_id: int
) -> Conversation:
    conversation = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id, Conversation.user_id == user_id
            )
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise AppError(404, "NOT_FOUND", "会话不存在")
    return conversation


async def list_conversations(
    db: AsyncSession, user_id: int, cursor: str | None, limit: int
) -> ConversationListOut:
    stmt = select(Conversation).where(Conversation.user_id == user_id)
    if cursor:
        cursor_time, cursor_id = _decode_cursor(cursor)
        stmt = stmt.where(
            or_(
                Conversation.updated_at < cursor_time,
                and_(Conversation.updated_at == cursor_time, Conversation.id < cursor_id),
            )
        )
    stmt = stmt.order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(limit + 1)
    rows = list((await db.execute(stmt)).scalars().all())
    has_more = len(rows) > limit
    items = rows[:limit]
    return ConversationListOut(
        items=[ConversationOut.model_validate(item) for item in items],
        next_cursor=_encode_cursor(items[-1]) if has_more and items else None,
        has_more=has_more,
    )


async def create_conversation(
    db: AsyncSession, user_id: int, payload: ConversationCreate
) -> ConversationOut:
    conversation = Conversation(user_id=user_id, title=payload.title)
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return ConversationOut.model_validate(conversation)


async def update_conversation(
    db: AsyncSession, conversation_id: int, user_id: int, payload: ConversationUpdate
) -> ConversationOut:
    conversation = await get_owned_conversation(db, conversation_id, user_id)
    conversation.title = payload.title
    conversation.updated_at = utcnow()
    await db.commit()
    await db.refresh(conversation)
    return ConversationOut.model_validate(conversation)


async def delete_conversation(db: AsyncSession, conversation_id: int, user_id: int) -> None:
    conversation = await get_owned_conversation(db, conversation_id, user_id)
    cancel_conversation(conversation.id)
    await db.delete(conversation)
    await db.commit()


async def list_messages(
    db: AsyncSession,
    conversation_id: int,
    user_id: int,
    before_id: int | None,
    limit: int,
) -> MessageListOut:
    await get_owned_conversation(db, conversation_id, user_id)
    stmt = select(Message).where(Message.conversation_id == conversation_id)
    if before_id is not None:
        stmt = stmt.where(Message.id < before_id)
    stmt = stmt.order_by(Message.id.desc()).limit(limit + 1)
    rows = list((await db.execute(stmt)).scalars().all())
    has_more = len(rows) > limit
    items = list(reversed(rows[:limit]))
    return MessageListOut(
        items=[MessageOut.model_validate(item) for item in items],
        has_more=has_more,
        next_before_id=items[0].id if has_more and items else None,
    )
