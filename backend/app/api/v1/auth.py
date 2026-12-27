from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select

from app.api.dependencies import CurrentUser, Database, require_roles
from app.core.security import COOKIE, digest
from app.models.auth import AuditLog, Role, Session, User
from app.schemas.auth import Login, PasswordChange, Profile, Registration
from app.services import auth

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


WRITE_SCHEMA = {
    "parameters": [
        {
            "name": "X-LogMind-Request",
            "in": "header",
            "required": True,
            "schema": {"type": "string", "enum": ["1"], "default": "1"},
        }
    ]
}


async def sign_in(request: Request, response: Response, db: Database, user: User) -> User:
    settings = request.app.state.settings
    lifetime = settings.session_hours * 3600
    token = await auth.issue(db, user, request.cookies.get(COOKIE, ""), lifetime)
    response.set_cookie(
        COOKIE,
        token,
        max_age=lifetime,
        path="/api",
        httponly=True,
        samesite="strict",
        secure=settings.secure_cookie,
    )
    return user


@router.post("/register", openapi_extra=WRITE_SCHEMA, response_model=Profile, status_code=201)
async def register(data: Registration, request: Request, response: Response, db: Database) -> User:
    user = await auth.register(db, request.app.state.passwords, data)
    return await sign_in(request, response, db, user)


@router.post("/login", openapi_extra=WRITE_SCHEMA, response_model=Profile)
async def login(data: Login, request: Request, response: Response, db: Database) -> User:
    user = await auth.login(db, request.app.state.passwords, data)
    return await sign_in(request, response, db, user)


@router.get("/me", response_model=Profile)
async def me(user: CurrentUser) -> User:
    return user


def clear_session(response: Response, request: Request) -> None:
    response.delete_cookie(
        COOKIE,
        path="/api",
        httponly=True,
        samesite="strict",
        secure=request.app.state.settings.secure_cookie,
    )


@router.post("/logout", openapi_extra=WRITE_SCHEMA, status_code=204)
async def logout(request: Request, response: Response, db: Database, user: CurrentUser) -> None:
    session = digest(request.cookies[COOKIE])
    await db.execute(delete(Session).where(Session.token_hash == session))
    auth.record(db, user.id, "logout")
    await db.commit()
    request.app.state.streams.invalidate(user.id, session)
    clear_session(response, request)


@router.post("/logout-all", openapi_extra=WRITE_SCHEMA, status_code=204)
async def logout_all(request: Request, response: Response, db: Database, user: CurrentUser) -> None:
    await db.execute(delete(Session).where(Session.user_id == user.id))
    auth.record(db, user.id, "logout_all")
    await db.commit()
    request.app.state.streams.invalidate(user.id)
    clear_session(response, request)


@router.post("/change-password", openapi_extra=WRITE_SCHEMA, status_code=204)
async def password(
    data: PasswordChange, request: Request, response: Response, db: Database, user: CurrentUser
) -> None:
    await auth.change_password(db, request.app.state.passwords, user, data)
    request.app.state.streams.invalidate(user.id)
    clear_session(response, request)


@router.get("/audit")
async def audit(
    db: Database, admin: Annotated[User, Depends(require_roles(Role.admin))]
) -> list[dict]:
    """Return only this administrator's most recent account events."""
    events = await db.scalars(
        select(AuditLog).where(AuditLog.user_id == admin.id).order_by(AuditLog.id.desc()).limit(50)
    )
    return [
        {"action": item.action, "timestamp": item.timestamp.isoformat() + "Z"} for item in events
    ]
