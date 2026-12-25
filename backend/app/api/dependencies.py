from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import COOKIE, digest, utc_now
from app.models.auth import Role, Session, User


async def database(request: Request) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(request.app.state.engine, expire_on_commit=False) as db:
        yield db


Database = Annotated[AsyncSession, Depends(database)]


async def current_user(request: Request, db: Database) -> User:
    token = request.cookies.get(COOKIE, "")
    user = await db.scalar(
        select(User)
        .join(Session)
        .where(
            Session.token_hash == digest(token),
            Session.expires_at > utc_now(),
            User.is_active.is_(True),
        )
    )
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_roles(*roles: Role) -> Callable[..., Coroutine[Any, Any, User]]:
    async def authorize(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Insufficient permissions.")
        return user

    return authorize
