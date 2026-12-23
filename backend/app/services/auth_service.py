from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.db.base import utcnow
from app.models.user import AuthSession, User
from app.schemas.auth import AccessTokenResponse, AuthResponse, RegisterRequest, UserOut


def _truncate(value: str | None, length: int) -> str | None:
    if not value:
        return None
    return value[:length]


async def _create_session(
    db: AsyncSession,
    user_id: int,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[str, AuthSession]:
    raw_token, token_hash = new_refresh_token()
    session = AuthSession(
        user_id=user_id,
        refresh_token_hash=token_hash,
        user_agent=_truncate(user_agent, 255),
        ip_address=_truncate(ip_address, 45),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    await db.flush()
    return raw_token, session


async def register(
    db: AsyncSession,
    payload: RegisterRequest,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[AuthResponse, str]:
    email = payload.email.strip().lower()
    existing = (await db.execute(select(User.id).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise AppError(409, "EMAIL_TAKEN", "该邮箱已被注册")

    display_name = payload.display_name or email.split("@")[0][:30]
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=display_name,
    )
    db.add(user)
    try:
        await db.flush()
    except Exception:
        await db.rollback()
        raise AppError(409, "EMAIL_TAKEN", "该邮箱已被注册")

    raw_refresh, session = await _create_session(db, user.id, user_agent, ip_address)
    access_token, expires_in = create_access_token(user.id, session.id)
    await db.commit()
    await db.refresh(user)
    return (
        AuthResponse(
            user=UserOut.model_validate(user),
            access_token=access_token,
            expires_in=expires_in,
        ),
        raw_refresh,
    )


async def login(
    db: AsyncSession,
    email: str,
    password: str,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[AuthResponse, str]:
    normalized = email.strip().lower()
    user = (await db.execute(select(User).where(User.email == normalized))).scalar_one_or_none()
    if user is None or not verify_password(user.password_hash, password):
        raise AppError(401, "INVALID_CREDENTIALS", "邮箱或密码错误")

    raw_refresh, session = await _create_session(db, user.id, user_agent, ip_address)
    access_token, expires_in = create_access_token(user.id, session.id)
    await db.commit()
    return (
        AuthResponse(
            user=UserOut.model_validate(user),
            access_token=access_token,
            expires_in=expires_in,
        ),
        raw_refresh,
    )


async def refresh(db: AsyncSession, raw_refresh: str | None) -> tuple[AccessTokenResponse, str]:
    if not raw_refresh:
        raise AppError(401, "UNAUTHORIZED", "登录状态已失效，请重新登录")

    token_hash = hash_refresh_token(raw_refresh)
    session = (
        await db.execute(select(AuthSession).where(AuthSession.refresh_token_hash == token_hash))
    ).scalar_one_or_none()
    now = utcnow()
    if session is None or session.revoked_at is not None or session.expires_at <= now:
        raise AppError(401, "UNAUTHORIZED", "登录状态已失效，请重新登录")

    # 轮换 refresh token：撤销旧会话，创建新会话
    session.revoked_at = now
    raw_new, new_session = await _create_session(
        db, session.user_id, session.user_agent, session.ip_address
    )
    access_token, expires_in = create_access_token(session.user_id, new_session.id)
    await db.commit()
    return AccessTokenResponse(access_token=access_token, expires_in=expires_in), raw_new


async def logout(db: AsyncSession, raw_refresh: str | None) -> None:
    if not raw_refresh:
        return
    token_hash = hash_refresh_token(raw_refresh)
    session = (
        await db.execute(select(AuthSession).where(AuthSession.refresh_token_hash == token_hash))
    ).scalar_one_or_none()
    if session is not None and session.revoked_at is None:
        session.revoked_at = utcnow()
        await db.commit()
