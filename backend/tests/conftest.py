import os

# 必须在导入 app 之前设置环境变量（覆盖 backend/.env）
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = (
    "mysql+asyncmy://root:root@127.0.0.1:3306/deepseek_chat_test?charset=utf8mb4"
)
os.environ["JWT_SECRET"] = "test-secret-key-at-least-32-characters-long"
os.environ["LLM_PROVIDER"] = "fake"
os.environ["FAKE_LLM_DELAY_MS"] = "0"
os.environ["SEARCH_PROVIDER"] = "bing"
os.environ["COOKIE_SECURE"] = "false"

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402

import app.models  # noqa: F401,E402
from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture(autouse=True)
async def prepare_database():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest_asyncio.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
