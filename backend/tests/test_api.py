import asyncio
import json
import uuid

from app.adapters.llm import LLMError, StreamChunk
from app.adapters.search import BingRssSearchProvider
from app.core.config import settings
from app.services import chat_runtime


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    event = "message"
    data_lines: list[str] = []
    for line in text.splitlines():
        if line == "":
            if data_lines:
                events.append((event, json.loads("\n".join(data_lines))))
            event = "message"
            data_lines = []
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].strip())
    if data_lines:
        events.append((event, json.loads("\n".join(data_lines))))
    return events


async def register(client, email: str | None = None, name: str = "测试用户") -> dict:
    email = email or f"u{uuid.uuid4().hex[:10]}@example.com"
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Passw0rd!", "display_name": name},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return {
        "email": email,
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
        "user": data["user"],
    }


async def create_conversation(client, headers: dict) -> int:
    res = await client.post("/api/v1/conversations", json={}, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def test_auth_register_login_refresh_logout(client):
    user = await register(client, "alice@example.com")
    assert user["user"]["email"] == "alice@example.com"

    # 重复邮箱
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "ALICE@example.com", "password": "Passw0rd!"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "EMAIL_TAKEN"

    # 弱密码
    res = await client.post(
        "/api/v1/auth/register", json={"email": "weak@example.com", "password": "12345678"}
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    # 登录失败统一提示
    res = await client.post(
        "/api/v1/auth/login", json={"email": "alice@example.com", "password": "bad-pass1"}
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # 登录成功
    res = await client.post(
        "/api/v1/auth/login", json={"email": "alice@example.com", "password": "Passw0rd!"}
    )
    assert res.status_code == 200
    old_token = res.json()["access_token"]
    old_headers = {"Authorization": f"Bearer {old_token}"}
    assert (await client.get("/api/v1/auth/me", headers=old_headers)).status_code == 200

    # 刷新后旧 access token 因会话撤销而失效
    res = await client.post("/api/v1/auth/refresh")
    assert res.status_code == 200
    new_headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=old_headers)).status_code == 401
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200

    # 退出后 refresh 失效
    res = await client.post("/api/v1/auth/logout")
    assert res.status_code == 204
    res = await client.post("/api/v1/auth/refresh")
    assert res.status_code == 401


async def test_conversation_crud_and_ownership(client):
    user_a = await register(client, name="用户A")
    user_b = await register(client, name="用户B")
    headers_a = user_a["headers"]
    headers_b = user_b["headers"]

    conv_id = await create_conversation(client, headers_a)

    # 重命名 + 空白规范化
    res = await client.patch(
        f"/api/v1/conversations/{conv_id}", json={"title": "  我的   会话  "}, headers=headers_a
    )
    assert res.status_code == 200
    assert res.json()["title"] == "我的 会话"

    # 空标题 / 超长标题
    assert (
        await client.patch(f"/api/v1/conversations/{conv_id}", json={"title": "  "}, headers=headers_a)
    ).status_code == 422
    assert (
        await client.patch(
            f"/api/v1/conversations/{conv_id}", json={"title": "x" * 101}, headers=headers_a
        )
    ).status_code == 422

    # 他人访问统一 404
    assert (await client.get(f"/api/v1/conversations/{conv_id}", headers=headers_b)).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/conversations/{conv_id}", json={"title": "越权"}, headers=headers_b
        )
    ).status_code == 404
    assert (await client.delete(f"/api/v1/conversations/{conv_id}", headers=headers_b)).status_code == 404
    assert (
        await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers_b)
    ).status_code == 404

    # 列表只返回本人会话
    res = await client.get("/api/v1/conversations", headers=headers_b)
    assert res.json()["items"] == []

    # 删除
    res = await client.delete(f"/api/v1/conversations/{conv_id}", headers=headers_a)
    assert res.status_code == 204
    assert (await client.get(f"/api/v1/conversations/{conv_id}", headers=headers_a)).status_code == 404


async def test_conversation_pagination(client):
    user = await register(client)
    headers = user["headers"]
    created_ids = []
    for i in range(5):
        res = await client.post(
            "/api/v1/conversations", json={"title": f"会话 {i}"}, headers=headers
        )
        created_ids.append(res.json()["id"])

    res = await client.get("/api/v1/conversations?limit=2", headers=headers)
    data = res.json()
    assert len(data["items"]) == 2
    assert data["has_more"] is True
    assert data["next_cursor"]

    seen = {item["id"] for item in data["items"]}
    cursor = data["next_cursor"]
    while cursor:
        res = await client.get(
            f"/api/v1/conversations?limit=2&cursor={cursor}", headers=headers
        )
        page = res.json()
        for item in page["items"]:
            assert item["id"] not in seen
            seen.add(item["id"])
        cursor = page["next_cursor"] if page["has_more"] else None
    assert seen == set(created_ids)

    # 非法游标
    res = await client.get("/api/v1/conversations?cursor=not-a-cursor", headers=headers)
    assert res.status_code == 400


async def test_chat_stream_with_thinking_and_model_persistence(client):
    user = await register(client)
    headers = user["headers"]
    conv_id = await create_conversation(client, headers)

    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={
            "content": "请用 Markdown 介绍 SSE 流式输出",
            "model": "v4pro",
            "thinking": True,
            "web_search": False,
            "client_request_id": "req-thinking-1",
        },
    )
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(res.text)
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert "title" in names
    assert "reasoning" in names
    assert "content" in names

    meta = events[0][1]
    assert meta["model"] == "v4pro"
    assert meta["thinking"] is True
    done = events[-1][1]
    assert done["status"] == "completed"
    assert done["usage"]["total_tokens"] > 0

    res = await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers)
    items = res.json()["items"]
    assert [m["role"] for m in items] == ["user", "assistant"]
    assistant = items[1]
    assert assistant["status"] == "completed"
    assert assistant["model"] == "v4pro"
    assert assistant["thinking_enabled"] is True
    assert assistant["reasoning_content"]
    assert "```" in assistant["content"]
    assert assistant["usage"]["total_tokens"] == done["usage"]["total_tokens"]

    res = await client.get(f"/api/v1/conversations/{conv_id}", headers=headers)
    assert res.json()["title"].startswith("请用 Markdown")
    assert res.json()["last_model"] == "v4pro"

    # 相同 request_id 重复提交返回 409
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "重复", "client_request_id": "req-thinking-1"},
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "DUPLICATE_REQUEST"


async def test_chat_stream_without_thinking_has_no_reasoning(client):
    user = await register(client)
    headers = user["headers"]
    conv_id = await create_conversation(client, headers)
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "你好", "model": "flash", "thinking": False, "web_search": False},
    )
    events = parse_sse(res.text)
    assert "reasoning" not in [name for name, _ in events]
    done = events[-1][1]
    assert done["status"] == "completed"
    res = await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers)
    assistant = res.json()["items"][-1]
    assert assistant["reasoning_content"] is None
    assert assistant["model"] == "flash"


async def test_web_search_success_and_failure_degrade(client, monkeypatch):
    user = await register(client)
    headers = user["headers"]

    async def fake_search(self, query: str, top_k: int) -> list[dict]:
        return [
            {
                "index": 1,
                "title": "示例来源",
                "url": "https://example.com/news",
                "snippet": "这是一段搜索摘要",
            }
        ]

    monkeypatch.setattr(BingRssSearchProvider, "search", fake_search)
    monkeypatch.setattr(settings, "search_provider", "bing")

    conv_id = await create_conversation(client, headers)
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "今天有什么新闻", "model": "flash", "web_search": True},
    )
    events = parse_sse(res.text)
    names = [name for name, _ in events]
    assert "search_results" in names
    search_statuses = [data["stage"] for name, data in events if name == "search_status"]
    assert search_statuses == ["searching", "completed"]
    assert events[-1][1]["status"] == "completed"
    messages = (await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers)).json()["items"]
    assert messages[-1]["sources"][0]["url"] == "https://example.com/news"

    # 搜索失败降级：仍继续回答并保存空来源
    async def failing_search(self, query: str, top_k: int) -> list[dict]:
        from app.adapters.search import SearchError

        raise SearchError("timeout")

    monkeypatch.setattr(BingRssSearchProvider, "search", failing_search)
    conv_id2 = await create_conversation(client, headers)
    res = await client.post(
        f"/api/v1/conversations/{conv_id2}/messages/stream",
        headers=headers,
        json={"content": "搜索失败测试", "model": "flash", "web_search": True},
    )
    events = parse_sse(res.text)
    failed_statuses = [
        data for name, data in events if name == "search_status" and data["stage"] == "failed"
    ]
    assert failed_statuses and failed_statuses[0]["reason"] == "timeout"
    assert events[-1][0] == "done"
    assert events[-1][1]["status"] == "completed"
    messages = (await client.get(f"/api/v1/conversations/{conv_id2}/messages", headers=headers)).json()["items"]
    assert messages[-1]["sources"] is None

    # 未配置搜索：写入前返回 503
    monkeypatch.setattr(settings, "search_provider", "none")
    conv_id3 = await create_conversation(client, headers)
    res = await client.post(
        f"/api/v1/conversations/{conv_id3}/messages/stream",
        headers=headers,
        json={"content": "未配置搜索", "web_search": True},
    )
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "FEATURE_UNAVAILABLE"
    messages = (await client.get(f"/api/v1/conversations/{conv_id3}/messages", headers=headers)).json()["items"]
    assert messages == []


async def test_stream_error_event_and_failed_message(client, monkeypatch):
    class FailingProvider:
        async def stream_chat(self, request):
            raise LLMError("UPSTREAM_ERROR", "模型服务暂时不可用，请稍后重试", retryable=True)
            yield StreamChunk(type="content")

    monkeypatch.setattr(
        "app.services.chat_service.get_llm_provider", lambda: FailingProvider()
    )
    user = await register(client)
    headers = user["headers"]
    conv_id = await create_conversation(client, headers)
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "触发上游错误"},
    )
    events = parse_sse(res.text)
    assert events[-1][0] == "error"
    assert events[-1][1]["code"] == "UPSTREAM_ERROR"
    messages = (await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers)).json()["items"]
    assistant = messages[-1]
    assert assistant["status"] == "failed"
    assert assistant["error_message"] == "模型服务暂时不可用，请稍后重试"


async def test_stop_generation_persists_partial_content(client, monkeypatch):
    monkeypatch.setattr(settings, "fake_llm_delay_ms", 30)
    user = await register(client)
    headers = user["headers"]
    conv_id = await create_conversation(client, headers)

    task = asyncio.create_task(
        client.post(
            f"/api/v1/conversations/{conv_id}/messages/stream",
            headers=headers,
            json={"content": "测试停止生成", "model": "flash", "thinking": False},
        )
    )

    assistant_id = None
    for _ in range(100):
        if chat_runtime.active_streams:
            assistant_id = next(iter(chat_runtime.active_streams))
            break
        await asyncio.sleep(0.05)
    assert assistant_id is not None

    # 等待部分正文产生，再停止
    await asyncio.sleep(0.4)
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/{assistant_id}/stop", headers=headers
    )
    assert res.status_code == 202

    res = await asyncio.wait_for(task, timeout=10)
    events = parse_sse(res.text)
    assert events[-1][0] == "done"
    assert events[-1][1]["status"] == "stopped"
    assert events[-1][1]["finish_reason"] == "stopped"

    messages = (await client.get(f"/api/v1/conversations/{conv_id}/messages", headers=headers)).json()["items"]
    assistant = messages[-1]
    assert assistant["status"] == "stopped"
    assert assistant["content"]
    # 停止后重复调用返回 409
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/{assistant_id}/stop", headers=headers
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "STREAM_NOT_ACTIVE"


async def test_invalid_chat_input(client):
    user = await register(client)
    headers = user["headers"]
    conv_id = await create_conversation(client, headers)
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "   ", "model": "flash"},
    )
    assert res.status_code == 422
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "你好", "model": "unknown"},
    )
    assert res.status_code == 422
    res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "x" * 16001, "model": "flash"},
    )
    assert res.status_code == 422
