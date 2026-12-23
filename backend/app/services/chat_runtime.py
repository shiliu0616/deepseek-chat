"""进程内活动流注册表（单 worker 部署）。

用于：
- 判断某个会话是否已有进行中的生成（CONVERSATION_BUSY）
- 停止生成：向 StreamControl 发送取消信号
- 删除会话前取消其活动流

多 worker 部署时需要替换为 Redis Pub/Sub 等跨进程方案。
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field


@dataclass
class StreamControl:
    assistant_message_id: int
    conversation_id: int
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)


active_streams: dict[int, StreamControl] = {}
active_conversations: set[int] = set()


def is_conversation_busy(conversation_id: int) -> bool:
    return conversation_id in active_conversations


def reserve_conversation(conversation_id: int) -> bool:
    """尝试占用会话。返回 False 表示已有活动流。"""
    if conversation_id in active_conversations:
        return False
    active_conversations.add(conversation_id)
    return True


def release_conversation(conversation_id: int) -> None:
    active_conversations.discard(conversation_id)


def register_stream(control: StreamControl) -> None:
    active_streams[control.assistant_message_id] = control


def get_stream(assistant_message_id: int) -> StreamControl | None:
    return active_streams.get(assistant_message_id)


def unregister_stream(assistant_message_id: int) -> None:
    active_streams.pop(assistant_message_id, None)


def cancel_stream(assistant_message_id: int) -> bool:
    control = active_streams.get(assistant_message_id)
    if control is None:
        return False
    control.cancel_event.set()
    return True


def cancel_conversation(conversation_id: int) -> None:
    for control in list(active_streams.values()):
        if control.conversation_id == conversation_id:
            control.cancel_event.set()
