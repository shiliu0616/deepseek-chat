from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.core.deps import CurrentUser, DbSession
from app.schemas.conversation import (
    ConversationCreate,
    ConversationListOut,
    ConversationOut,
    ConversationUpdate,
)
from app.schemas.message import MessageListOut
from app.services import conversation_service

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=ConversationListOut)
async def list_conversations(
    current_user: CurrentUser,
    db: DbSession,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> ConversationListOut:
    return await conversation_service.list_conversations(db, current_user.id, cursor, limit)


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> ConversationOut:
    return await conversation_service.create_conversation(db, current_user.id, payload)


@router.get("/{conversation_id}", response_model=ConversationOut)
async def get_conversation(
    conversation_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> ConversationOut:
    conversation = await conversation_service.get_owned_conversation(
        db, conversation_id, current_user.id
    )
    return ConversationOut.model_validate(conversation)


@router.patch("/{conversation_id}", response_model=ConversationOut)
async def update_conversation(
    conversation_id: int,
    payload: ConversationUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> ConversationOut:
    return await conversation_service.update_conversation(
        db, conversation_id, current_user.id, payload
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    await conversation_service.delete_conversation(db, conversation_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/messages", response_model=MessageListOut)
async def list_messages(
    conversation_id: int,
    current_user: CurrentUser,
    db: DbSession,
    before_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> MessageListOut:
    return await conversation_service.list_messages(
        db, conversation_id, current_user.id, before_id, limit
    )
