"""LLM 适配器：业务层只认识 flash / v4pro、thinking 开关与统一 StreamChunk。"""

from __future__ import annotations

import asyncio
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncIterator, Literal

import httpx

from app.core.config import Settings, settings

logger = logging.getLogger(__name__)

MODEL_KEYS = ("flash", "v4pro")


@dataclass
class LLMRequest:
    messages: list[dict[str, str]]
    model_key: str
    thinking: bool = False
    user_content: str = ""


@dataclass
class StreamChunk:
    type: Literal["reasoning", "content", "usage", "finish"]
    delta: str = ""
    usage: dict | None = None
    finish_reason: str | None = None


class LLMError(Exception):
    def __init__(self, code: str, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class LLMProvider(ABC):
    @abstractmethod
    def stream_chat(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        raise NotImplementedError


def _normalize_usage(raw: dict | None) -> dict:
    raw = raw or {}
    prompt = int(raw.get("prompt_tokens") or 0)
    completion = int(raw.get("completion_tokens") or 0)
    details = raw.get("completion_tokens_details") or {}
    reasoning = raw.get("reasoning_tokens")
    if reasoning is None:
        reasoning = details.get("reasoning_tokens") or 0
    total = int(raw.get("total_tokens") or (prompt + completion))
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "reasoning_tokens": int(reasoning or 0),
        "total_tokens": total,
    }


def _normalize_finish_reason(value: str | None) -> str:
    if value in ("stop", "length", "content_filter"):
        return value
    if value in ("tool_calls", "function_call"):
        return "stop"
    return "stop"


class FakeLLMProvider(LLMProvider):
    """无 API Key 时用于本地联调与自动化测试的模拟流式模型。"""

    def __init__(self, app_settings: Settings = settings) -> None:
        self.settings = app_settings

    async def stream_chat(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        delay = max(self.settings.fake_llm_delay_ms, 0) / 1000
        user_text = request.user_content
        if not user_text:
            for message in reversed(request.messages):
                if message.get("role") == "user":
                    user_text = message.get("content", "")
                    break
        short = " ".join(user_text.split())[:40] or "你的问题"
        model_label = "DeepSeek Flash" if request.model_key == "flash" else "DeepSeek V4 Pro"
        has_search = any("参考资料" in m.get("content", "") for m in request.messages if m.get("role") == "system")

        reasoning = ""
        if request.thinking:
            reasoning = (
                f"用户的问题是「{short}」。\n"
                f"1. 先明确问题的核心诉求，判断需要给出概念解释还是可执行步骤。\n"
                f"2. 当前使用 {model_label} 模型，{'已开启联网搜索，可结合参考资料中的信息作答。' if has_search else '未开启联网搜索，将基于已有知识回答。'}\n"
                "3. 回答结构采用「核心结论 → 要点拆解 → 示例 → 总结」，并用 Markdown 清晰排版。\n"
            )
            for i in range(0, len(reasoning), 8):
                if delay:
                    await asyncio.sleep(delay)
                yield StreamChunk(type="reasoning", delta=reasoning[i : i + 8])

        search_hint = ""
        if has_search:
            search_hint = "\n> 本次回答已结合联网搜索资料，具体来源见回答下方列表。\n"

        content = f"""## 关于「{short}」

这是由 **{model_label}** 生成的模拟回答（当前后端使用 `LLM_PROVIDER=fake`，配置真实 `LLM_API_KEY` 后即可调用 DeepSeek 接口）。
{search_hint}
### 核心要点

1. **先理解需求**：把问题拆成「目标、输入、输出」三个部分。
2. **再选择方案**：优先使用成熟、简单的实现，避免过度设计。
3. **最后验证结果**：通过测试或实际运行确认行为符合预期。

### 示例代码

```python
def hello(name: str) -> str:
    \"\"\"返回一句问候语。\"\"\"
    return f"你好，{{name}}！"


if __name__ == "__main__":
    print(hello("{short[:12]}"))
```

### 模型对比

| 模型 | 特点 | 适用场景 |
| --- | --- | --- |
| DeepSeek Flash | 响应快、成本低 | 日常问答、简单写作 |
| DeepSeek V4 Pro | 推理更强、回答更深入 | 复杂分析、代码与方案设计 |

> 如果你需要更详细的展开，可以继续追问。
"""
        for i in range(0, len(content), 6):
            if delay:
                await asyncio.sleep(delay)
            yield StreamChunk(type="content", delta=content[i : i + 6])

        prompt_tokens = sum(len(m.get("content", "")) for m in request.messages) // 2 + 20
        completion_tokens = (len(reasoning) + len(content)) // 2 + 10
        reasoning_tokens = len(reasoning) // 2 if request.thinking else 0
        yield StreamChunk(
            type="usage",
            usage={
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "reasoning_tokens": reasoning_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
            },
        )
        yield StreamChunk(type="finish", finish_reason="stop")


class DeepSeekProvider(LLMProvider):
    """DeepSeek OpenAI 兼容流式接口适配器。

    模型 ID 与深度思考参数均由配置/本适配器负责翻译：
    - model_key=flash  -> settings.llm_model_flash_id
    - model_key=v4pro  -> settings.llm_model_v4pro_id
    - thinking=True    -> 请求体增加 thinking={"type": "enabled"}（可通过环境变量关闭）
    实际字段请以接入时 DeepSeek 官方文档为准，仅需调整本类。
    """

    def __init__(self, app_settings: Settings = settings) -> None:
        self.settings = app_settings

    def _model_id(self, model_key: str) -> str:
        if model_key == "flash":
            return self.settings.llm_model_flash_id
        if model_key == "v4pro":
            return self.settings.llm_model_v4pro_id
        raise LLMError("VALIDATION_ERROR", f"不支持的模型：{model_key}", retryable=False)

    def _build_payload(self, request: LLMRequest) -> dict:
        payload: dict = {
            "model": self._model_id(request.model_key),
            "messages": request.messages,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if self.settings.llm_send_thinking_param:
            # DeepSeek 官方接口默认开启思考，必须显式传 disabled 才能关闭
            payload["thinking"] = {"type": "enabled" if request.thinking else "disabled"}
        return payload

    @staticmethod
    def _map_http_error(status_code: int, body: str) -> LLMError:
        message = ""
        try:
            data = json.loads(body)
            err = data.get("error") if isinstance(data, dict) else None
            if isinstance(err, dict):
                message = err.get("message") or ""
            elif isinstance(err, str):
                message = err
        except Exception:
            message = body[:200]

        if status_code == 429:
            return LLMError("UPSTREAM_RATE_LIMITED", "模型服务繁忙，请稍后重试", retryable=True)
        if status_code in (401, 403):
            return LLMError("UPSTREAM_ERROR", "模型服务认证失败，请检查 API Key 配置", retryable=False)
        if status_code == 400 and "context" in message.lower():
            return LLMError("CONTEXT_TOO_LONG", "对话内容超出模型上下文限制，请新建会话或缩短问题", retryable=False)
        if status_code >= 500:
            return LLMError("UPSTREAM_ERROR", "模型服务暂时不可用，请稍后重试", retryable=True)
        return LLMError(
            "UPSTREAM_ERROR",
            f"模型服务返回错误（{status_code}）：{message[:120]}" if message else "模型请求失败",
            retryable=False,
        )

    async def _stream_once(
        self, client: httpx.AsyncClient, payload: dict, headers: dict
    ) -> AsyncIterator[StreamChunk]:
        url = f"{self.settings.llm_api_base_url.rstrip('/')}/chat/completions"
        had_output = False
        finish_reason = "stop"
        try:
            async with client.stream("POST", url, json=payload, headers=headers) as resp:
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode("utf-8", errors="replace")
                    raise self._map_http_error(resp.status_code, body)

                content_type = resp.headers.get("content-type", "")
                if "text/event-stream" not in content_type:
                    body = (await resp.aread()).decode("utf-8", errors="replace")
                    try:
                        data = json.loads(body)
                    except Exception:
                        raise LLMError("UPSTREAM_ERROR", "模型服务返回了无法解析的响应", retryable=False)
                    if isinstance(data, dict) and data.get("error"):
                        err = data["error"]
                        message = err.get("message") if isinstance(err, dict) else str(err)
                        raise LLMError("UPSTREAM_ERROR", message or "模型请求失败", retryable=False)
                    choices = data.get("choices") or []
                    if choices:
                        message = choices[0].get("message") or {}
                        reasoning = message.get("reasoning_content") or message.get("reasoning")
                        if reasoning:
                            had_output = True
                            yield StreamChunk(type="reasoning", delta=str(reasoning))
                        if message.get("content"):
                            had_output = True
                            yield StreamChunk(type="content", delta=str(message["content"]))
                        finish_reason = _normalize_finish_reason(choices[0].get("finish_reason"))
                    if data.get("usage"):
                        yield StreamChunk(type="usage", usage=_normalize_usage(data["usage"]))
                    yield StreamChunk(type="finish", finish_reason=finish_reason)
                    return

                data_lines: list[str] = []
                async for line in resp.aiter_lines():
                    if line == "":
                        if not data_lines:
                            continue
                        raw = "\n".join(data_lines)
                        data_lines.clear()
                        if raw.strip() == "[DONE]":
                            break
                        try:
                            obj = json.loads(raw)
                        except json.JSONDecodeError:
                            logger.warning("忽略无法解析的上游 SSE 数据: %s", raw[:200])
                            continue
                        if isinstance(obj, dict) and obj.get("error"):
                            err = obj["error"]
                            message = err.get("message") if isinstance(err, dict) else str(err)
                            raise LLMError("UPSTREAM_ERROR", message or "模型服务返回错误", retryable=False)
                        usage = obj.get("usage") if isinstance(obj, dict) else None
                        if usage:
                            yield StreamChunk(type="usage", usage=_normalize_usage(usage))
                        choices = obj.get("choices") or []
                        if not choices:
                            continue
                        choice = choices[0]
                        delta = choice.get("delta") or {}
                        reasoning = delta.get("reasoning_content") or delta.get("reasoning")
                        if reasoning:
                            had_output = True
                            yield StreamChunk(type="reasoning", delta=str(reasoning))
                        if delta.get("content"):
                            had_output = True
                            yield StreamChunk(type="content", delta=str(delta["content"]))
                        if choice.get("finish_reason"):
                            finish_reason = _normalize_finish_reason(choice.get("finish_reason"))
                    elif line.startswith(":"):
                        continue
                    elif line.startswith("data:"):
                        data_lines.append(line[5:].lstrip())
                if data_lines:
                    raw = "\n".join(data_lines)
                    if raw.strip() != "[DONE]":
                        try:
                            obj = json.loads(raw)
                            choices = obj.get("choices") or []
                            if choices:
                                delta = choices[0].get("delta") or {}
                                if delta.get("content"):
                                    yield StreamChunk(type="content", delta=str(delta["content"]))
                                if choices[0].get("finish_reason"):
                                    finish_reason = _normalize_finish_reason(choices[0].get("finish_reason"))
                            if obj.get("usage"):
                                yield StreamChunk(type="usage", usage=_normalize_usage(obj["usage"]))
                        except Exception:
                            pass
                yield StreamChunk(type="finish", finish_reason=finish_reason)
        except LLMError:
            raise
        except httpx.TimeoutException as exc:
            code = "UPSTREAM_TIMEOUT"
            message = "模型响应超时，请稍后重试"
            retryable = not had_output
            raise LLMError(code, message, retryable=retryable) from exc
        except httpx.HTTPError as exc:
            raise LLMError(
                "UPSTREAM_ERROR", "无法连接模型服务，请检查网络后重试", retryable=not had_output
            ) from exc

    async def stream_chat(self, request: LLMRequest) -> AsyncIterator[StreamChunk]:
        if not self.settings.llm_api_key:
            raise LLMError("UPSTREAM_ERROR", "未配置 LLM_API_KEY，请在 .env 中配置后重试", retryable=False)

        payload = self._build_payload(request)
        headers = {
            "Authorization": f"Bearer {self.settings.llm_api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }
        timeout = httpx.Timeout(
            connect=self.settings.llm_connect_timeout_seconds,
            read=self.settings.llm_read_timeout_seconds,
            write=10.0,
            pool=10.0,
        )
        attempts = max(self.settings.llm_max_retries, 0) + 1
        last_error: LLMError | None = None
        async with httpx.AsyncClient(timeout=timeout) as client:
            for attempt in range(attempts):
                emitted = False
                try:
                    async for chunk in self._stream_once(client, payload, headers):
                        emitted = True
                        yield chunk
                    return
                except LLMError as exc:
                    last_error = exc
                    if emitted or not exc.retryable or attempt >= attempts - 1:
                        raise
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    logger.exception("调用上游模型时发生未预期错误")
                    last_error = LLMError("UPSTREAM_ERROR", "模型服务调用失败", retryable=False)
                    if emitted:
                        raise last_error from exc
                if attempt < attempts - 1:
                    await asyncio.sleep(self.settings.llm_retry_backoff_seconds * (2**attempt))
            if last_error is not None:
                raise last_error


def get_llm_provider() -> LLMProvider:
    if settings.llm_provider.lower() == "fake":
        return FakeLLMProvider(settings)
    return DeepSeekProvider(settings)
