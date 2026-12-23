import jwt
import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.services.prompts import (
    build_llm_messages,
    build_search_context,
    estimate_tokens,
    make_search_query,
)
from app.services.title import make_auto_title


def test_password_hash_and_verify():
    hashed = hash_password("Passw0rd!")
    assert hashed != "Passw0rd!"
    assert verify_password(hashed, "Passw0rd!")
    assert not verify_password(hashed, "wrong-password")


def test_access_token_roundtrip():
    token, expires_in = create_access_token(user_id=7, session_id=99)
    assert expires_in > 0
    payload = decode_access_token(token)
    assert payload["sub"] == "7"
    assert payload["sid"] == 99
    assert payload["type"] == "access"


def test_access_token_rejects_tampering():
    token, _ = create_access_token(1, 1)
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(token + "x")


def test_refresh_token_is_random_and_hashed():
    raw1, hash1 = new_refresh_token()
    raw2, hash2 = new_refresh_token()
    assert raw1 != raw2
    assert hash1 == hash_refresh_token(raw1)
    assert len(hash1) == 64


def test_auto_title():
    assert make_auto_title("  你好   世界  ") == "你好 世界"
    long_text = "一" * 40
    title = make_auto_title(long_text)
    assert len(title) == 31
    assert title.endswith("…")


def test_estimate_tokens():
    assert estimate_tokens("你好世界") == 4
    assert estimate_tokens("abcdefgh") == 2


def test_build_search_context_declares_untrusted_sources():
    context = build_search_context(
        [{"index": 1, "title": "测试标题", "url": "https://example.com", "snippet": "摘要内容"}]
    )
    assert "不可信" in context
    assert "[1] 标题：测试标题" in context
    assert "https://example.com" in context


def test_make_search_query_collapses_whitespace():
    assert make_search_query("  hello\n\tworld  ") == "hello world"


def test_build_llm_messages_trims_oldest_pairs_but_keeps_current_user():
    history = [
        ("user", "旧问题" * 20),
        ("assistant", "旧回答" * 20),
        ("user", "当前问题"),
    ]
    messages = build_llm_messages("系统提示", history, max_messages=20, max_tokens=60)
    assert messages[0]["role"] == "system"
    assert messages[-1] == {"role": "user", "content": "当前问题"}
    assert len(messages) <= 3


def test_build_llm_messages_drops_leading_assistant():
    history = [("assistant", "孤立回答"), ("user", "问题"), ("assistant", "回答"), ("user", "追问")]
    messages = build_llm_messages("系统", history, 20, 1000)
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
