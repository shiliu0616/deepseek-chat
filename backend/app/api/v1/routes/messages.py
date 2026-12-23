from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession
from app.core.errors import AppError
from app.models.conversation import Message
from app.schemas.message import SendMessageRequest
from app.services import chat_runtime, chat_service, conversation_service

router = APIRouter(prefix="/conversations", tags=["chat"])


@router.post("/{conversation_id}/messages/stream")
async def stream_message(
    conversation_id: int,
    payload: SendMessageRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> StreamingResponse:
    conversation = await conversation_service.get_owned_conversation(
        db, conversation_id, current_user.id
    )
    generator, _ = await chat_service.prepare_chat_stream(db, conversation, payload)
    return StreamingResponse(
        generator,
        media_type="text/event-stream; charset=utf-8",
        headers=chat_service.SSE_HEADERS,
    )


@router.post(
    "/{conversation_id}/messages/{assistant_message_id}/stop",
    status_code=status.HTTP_202_ACCEPTED,
)
async def stop_message(
    conversation_id: int,
    assistant_message_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    await conversation_service.get_owned_conversation(db, conversation_id, current_user.id)
    message = (
        await db.execute(
            select(Message).where(
                Message.id == assistant_message_id,
                Message.conversation_id == conversation_id,
                Message.role == "assistant",
            )
        )
    ).scalar_one_or_none()
    if message is None:
        raise AppError(404, "NOT_FOUND", "消息不存在")
    if not chat_runtime.cancel_stream(assistant_message_id):
        raise AppError(409, "STREAM_NOT_ACTIVE", "当前消息已不在生成中")
    return {"accepted": True}
