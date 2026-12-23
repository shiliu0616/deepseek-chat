from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.llm import LLMError, LLMRequest, get_llm_provider
from app.adapters.search import SearchError, get_search_provider, is_search_available
from app.core.config import settings
from app.core.errors import AppError
from app.db.base import utcnow
from app.db.session import AsyncSessionLocal
from app.models.conversation import Conversation, Message
from app.schemas.message import SendMessageRequest
from app.services import chat_runtime
from app.services.chat_runtime import StreamControl
from app.services.prompts import (
    build_llm_messages,
    build_search_context,
    build_system_prompt,
    make_search_query,
)
from app.services.title import make_auto_title

logger = logging.getLogger(__name__)

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}

_SENTINEL = object()


def _sse(event: str, data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


def _iso(dt) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


async def _save_checkpoint(
    assistant_message_id: int, content: str, reasoning: str
) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Message)
            .where(Message.id == assistant_message_id, Message.status == "streaming")
            .values(
                content=content,
                reasoning_content=reasoning or None,
                updated_at=utcnow(),
            )
        )
        await db.commit()


async def _finalize_message(
    *,
    assistant_message_id: int,
    conversation_id: int,
    model: str,
    status: str,
    finish_reason: str | None,
    content: str,
    reasoning: str,
    sources: list[dict],
    usage: dict | None,
    error_message: str | None,
) -> None:
    now = utcnow()
    usage = usage or {}
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Message)
            .where(Message.id == assistant_message_id)
            .values(
                content=content,
                reasoning_content=reasoning or None,
                status=status,
                finish_reason=finish_reason,
                sources=sources or None,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                reasoning_tokens=usage.get("reasoning_tokens"),
                error_message=error_message[:500] if error_message else None,
                updated_at=now,
            )
        )
        await db.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(updated_at=now, last_model=model)
        )
        await db.commit()


async def cleanup_stale_streams() -> None:
    cutoff = utcnow() - timedelta(seconds=settings.stream_stale_seconds)
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(Message.id).where(Message.status == "streaming", Message.updated_at < cutoff)
            )
        ).scalars().all()
        stale_ids = [mid for mid in rows if mid not in chat_runtime.active_streams]
        if not stale_ids:
            return
        await db.execute(
            update(Message)
            .where(Message.id.in_(stale_ids))
            .values(
                status="failed",
                finish_reason="error",
                error_message="流已中断",
                updated_at=utcnow(),
            )
        )
        await db.commit()
        logger.warning("已将 %d 条僵死流消息标记为 failed", len(stale_ids))


async def stale_cleanup_loop(stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            await cleanup_stale_streams()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("清理僵死流失败")
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=60)


def cancel_all_streams() -> None:
    for control in list(chat_runtime.active_streams.values()):
        control.cancel_event.set()


async def prepare_chat_stream(
    db: AsyncSession,
    conversation: Conversation,
    payload: SendMessageRequest,
) -> tuple[AsyncIterator[str], dict]:
    """校验、落库、占用会话并返回 (SSE 事件生成器, meta 数据)。"""
    if payload.web_search and not is_search_available():
        raise AppError(503, "FEATURE_UNAVAILABLE", "联网搜索服务暂不可用，请关闭联网搜索后重试")

    conversation_id = conversation.id
    if not chat_runtime.reserve_conversation(conversation_id):
        raise AppError(409, "CONVERSATION_BUSY", "当前会话正在生成中，请稍候")

    try:
        request_id = payload.client_request_id or str(uuid.uuid4())
        duplicate = (
            await db.execute(
                select(Message.id).where(
                    Message.conversation_id == conversation_id,
                    Message.request_id == request_id,
                )
            )
        ).first()
        if duplicate is not None:
            raise AppError(409, "DUPLICATE_REQUEST", "该请求已提交，请勿重复发送")

        now = utcnow()
        user_message = Message(
            conversation_id=conversation_id,
            request_id=request_id,
            role="user",
            content=payload.content,
            status="completed",
            created_at=now,
            updated_at=now,
        )
        assistant_message = Message(
            conversation_id=conversation_id,
            request_id=request_id,
            role="assistant",
            content="",
            reasoning_content=None,
            status="streaming",
            model=payload.model,
            thinking_enabled=payload.thinking,
            web_search_enabled=payload.web_search,
            created_at=now,
            updated_at=now,
        )
        db.add_all([user_message, assistant_message])

        new_title: str | None = None
        if conversation.title == "新对话":
            new_title = make_auto_title(payload.content)
            conversation.title = new_title
        conversation.last_model = payload.model
        conversation.updated_at = now

        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise AppError(409, "DUPLICATE_REQUEST", "该请求已提交，请勿重复发送")

        await db.refresh(user_message)
        await db.refresh(assistant_message)
    except Exception:
        chat_runtime.release_conversation(conversation_id)
        raise

    control = StreamControl(
        assistant_message_id=assistant_message.id,
        conversation_id=conversation_id,
    )
    chat_runtime.register_stream(control)

    meta = {
        "request_id": request_id,
        "conversation_id": conversation_id,
        "user_message_id": user_message.id,
        "assistant_message_id": assistant_message.id,
        "model": payload.model,
        "thinking": payload.thinking,
        "web_search": payload.web_search,
        "created_at": _iso(now),
    }

    generator = _event_generator(
        conversation_id=conversation_id,
        assistant_message_id=assistant_message.id,
        request_id=request_id,
        user_content=payload.content,
        model=payload.model,
        thinking=payload.thinking,
        web_search=payload.web_search,
        new_title=new_title,
        control=control,
        meta=meta,
    )
    return generator, meta


async def _event_generator(
    *,
    conversation_id: int,
    assistant_message_id: int,
    request_id: str,
    user_content: str,
    model: str,
    thinking: bool,
    web_search: bool,
    new_title: str | None,
    control: StreamControl,
    meta: dict,
) -> AsyncIterator[str]:
    content_buf = ""
    reasoning_buf = ""
    sources: list[dict] = []
    usage: dict | None = None
    status = "stopped"
    finish_reason = "stop"
    error_event: dict | None = None
    producer_task: asyncio.Task | None = None
    last_checkpoint = time.monotonic()
    last_heartbeat = time.monotonic()

    try:
        yield _sse("meta", meta)
        if new_title:
            yield _sse("title", {"conversation_id": conversation_id, "title": new_title})

        search_context = ""
        if web_search:
            query = make_search_query(user_content)
            yield _sse("search_status", {"stage": "searching", "query": query})
            try:
                provider = get_search_provider()
                sources = await provider.search(query, settings.search_top_k)
                yield _sse("search_results", {"results": sources})
                yield _sse("search_status", {"stage": "completed", "query": query})
                search_context = build_search_context(sources)
            except SearchError as exc:
                sources = []
                logger.warning("联网搜索失败 request_id=%s reason=%s", request_id, exc.reason)
                yield _sse("search_status", {"stage": "failed", "reason": exc.reason})
            except Exception:
                sources = []
                logger.exception("联网搜索发生未预期错误 request_id=%s", request_id)
                yield _sse("search_status", {"stage": "failed", "reason": "provider_error"})

        # 构造上下文：本轮之前（含当前用户消息）的 completed/stopped 消息
        async with AsyncSessionLocal() as sdb:
            rows = (
                await sdb.execute(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.id < assistant_message_id,
                        Message.status.in_(("completed", "stopped")),
                    )
                    .order_by(Message.id.desc())
                    .limit(settings.chat_history_max_messages)
                )
            ).scalars().all()
        history = [
            (row.role, row.content)
            for row in reversed(rows)
            if row.content and row.content.strip()
        ]
        system_prompt = build_system_prompt(search_context)
        llm_messages = build_llm_messages(
            system_prompt,
            history,
            settings.chat_history_max_messages,
            settings.chat_history_max_tokens,
        )
        request = LLMRequest(
            messages=llm_messages,
            model_key=model,
            thinking=thinking,
            user_content=user_content,
        )
        provider = get_llm_provider()

        queue: asyncio.Queue = asyncio.Queue(maxsize=64)

        async def producer() -> None:
            try:
                async for chunk in provider.stream_chat(request):
                    await queue.put(chunk)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                with contextlib.suppress(Exception):
                    await queue.put(exc)
            finally:
                with contextlib.suppress(Exception):
                    await queue.put(_SENTINEL)

        producer_task = asyncio.create_task(producer())

        while True:
            if control.cancel_event.is_set():
                status = "stopped"
                finish_reason = "stopped"
                break

            try:
                item = await asyncio.wait_for(queue.get(), timeout=0.2)
            except asyncio.TimeoutError:
                now = time.monotonic()
                # 即使上游暂时没有输出，也定期 checkpoint 以刷新 updated_at，避免被误判为僵死流
                if now - last_checkpoint >= settings.stream_checkpoint_interval_seconds:
                    await _save_checkpoint(assistant_message_id, content_buf, reasoning_buf)
                    last_checkpoint = now
                if now - last_heartbeat >= settings.sse_heartbeat_seconds:
                    yield ": ping\n\n"
                    last_heartbeat = now
                continue

            if item is _SENTINEL:
                status = "completed"
                break
            if isinstance(item, LLMError):
                raise item
            if isinstance(item, Exception):
                raise item

            now = time.monotonic()
            if item.type == "reasoning":
                reasoning_buf += item.delta
                last_heartbeat = now
                yield _sse("reasoning", {"delta": item.delta})
            elif item.type == "content":
                content_buf += item.delta
                last_heartbeat = now
                yield _sse("content", {"delta": item.delta})
            elif item.type == "usage":
                usage = item.usage
            elif item.type == "finish":
                finish_reason = item.finish_reason or "stop"

            if now - last_checkpoint >= settings.stream_checkpoint_interval_seconds:
                await _save_checkpoint(assistant_message_id, content_buf, reasoning_buf)
                last_checkpoint = now

    except asyncio.CancelledError:
        # 客户端断开连接：保存已生成内容后继续向上传播取消
        status = "stopped"
        finish_reason = "stopped"
        raise
    except LLMError as exc:
        status = "failed"
        finish_reason = "error"
        error_event = {
            "code": exc.code,
            "message": exc.message,
            "retryable": exc.retryable,
            "assistant_message_id": assistant_message_id,
            "request_id": request_id,
        }
    except Exception:  # noqa: BLE001
        logger.exception("流式对话发生未预期错误 request_id=%s", request_id)
        status = "failed"
        finish_reason = "error"
        error_event = {
            "code": "INTERNAL_ERROR",
            "message": "服务器内部错误，请稍后重试",
            "retryable": True,
            "assistant_message_id": assistant_message_id,
            "request_id": request_id,
        }
    finally:
        if producer_task is not None and not producer_task.done():
            producer_task.cancel()
            with contextlib.suppress(BaseException):
                await asyncio.gather(producer_task, return_exceptions=True)
        elif producer_task is not None:
            with contextlib.suppress(BaseException):
                await asyncio.gather(producer_task, return_exceptions=True)
        chat_runtime.unregister_stream(assistant_message_id)
        chat_runtime.release_conversation(conversation_id)
        try:
            await asyncio.shield(
                _finalize_message(
                    assistant_message_id=assistant_message_id,
                    conversation_id=conversation_id,
                    model=model,
                    status=status,
                    finish_reason=finish_reason,
                    content=content_buf,
                    reasoning=reasoning_buf,
                    sources=sources,
                    usage=usage,
                    error_message=error_event["message"] if error_event else None,
                )
            )
        except Exception:
            logger.exception("保存流式消息最终状态失败 request_id=%s", request_id)

    if error_event is not None:
        yield _sse("error", error_event)
    else:
        yield _sse(
            "done",
            {
                "assistant_message_id": assistant_message_id,
                "status": status,
                "finish_reason": finish_reason,
                "usage": usage,
            },
        )
