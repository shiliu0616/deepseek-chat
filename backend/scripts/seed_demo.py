"""创建/确保演示账号存在。

用法：
    python -m scripts.seed_demo
    docker compose exec backend python -m scripts.seed_demo

可通过环境变量 DEMO_EMAIL / DEMO_PASSWORD 覆盖默认账号。
"""

import asyncio
import os

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models.user import User

DEMO_EMAIL = os.getenv("DEMO_EMAIL", "demo@example.com").strip().lower()
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "Demo1234")
DEMO_NAME = os.getenv("DEMO_NAME", "演示用户")


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        existing = (
            await db.execute(select(User).where(User.email == DEMO_EMAIL))
        ).scalar_one_or_none()
        if existing is not None:
            print(f"演示账号已存在: {DEMO_EMAIL}")
            return
        user = User(
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
            display_name=DEMO_NAME,
        )
        db.add(user)
        await db.commit()
        print(f"已创建演示账号: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(seed())
