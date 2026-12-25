import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Passwords, digest, utc_now
from app.models.auth import AuditLog, Role, Session, User
from app.schemas.auth import Login, PasswordChange, Registration


def record(db: AsyncSession, user_id: int | None, action: str, **details: str) -> None:
    db.add(
        AuditLog(
            user_id=user_id, entity_id=user_id, action=action, timestamp=utc_now(), details=details
        )
    )


async def register(db: AsyncSession, passwords: Passwords, data: Registration) -> User:
    password_hash = await passwords.hash(data.password.get_secret_value())
    now = utc_now()
    user = User(
        email=data.email.lower(),
        full_name=data.full_name,
        password_hash=password_hash,
        role=Role.developer,
        is_active=True,
        created_at=now,
        updated_at=now,
        last_login=now,
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "An account with this email already exists.") from exc
    record(db, user.id, "register")
    return user


async def login(db: AsyncSession, passwords: Passwords, data: Login) -> User:
    user = await db.scalar(select(User).where(User.email == data.email.lower()))
    valid = await passwords.verify(
        user.password_hash if user else None, data.password.get_secret_value()
    )
    if not valid or not user or not user.is_active:
        record(db, user.id if user else None, "login_failed")
        await db.commit()
        raise HTTPException(401, "Invalid email or password.")
    # Recheck after the expensive hash to exclude concurrent password resets.
    result = await db.execute(
        update(User)
        .where(
            User.id == user.id, User.password_hash == user.password_hash, User.is_active.is_(True)
        )
        .values(last_login=utc_now())
    )
    if result.rowcount != 1:
        raise HTTPException(401, "Please sign in again.")
    record(db, user.id, "login")
    return user


async def issue(db: AsyncSession, user: User, previous: str, lifetime: int) -> str:
    token = secrets.token_urlsafe(32)
    now = utc_now()
    await db.execute(
        delete(Session).where(
            (Session.expires_at <= now) | (Session.token_hash == digest(previous))
        )
    )
    db.add(
        Session(
            token_hash=digest(token),
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(seconds=lifetime),
        )
    )
    await db.commit()
    return token


async def change_password(
    db: AsyncSession, passwords: Passwords, user: User, data: PasswordChange
) -> None:
    old = data.current_password.get_secret_value()
    new = data.new_password.get_secret_value()
    if not await passwords.verify(user.password_hash, old):
        record(db, user.id, "password_change_failed")
        await db.commit()
        raise HTTPException(400, "Current password is incorrect.")
    if old == new:
        raise HTTPException(400, "Choose a different password.")
    encoded = await passwords.hash(new)
    result = await db.execute(
        update(User)
        .where(
            User.id == user.id, User.password_hash == user.password_hash, User.is_active.is_(True)
        )
        .values(password_hash=encoded, updated_at=utc_now())
    )
    if result.rowcount != 1:
        raise HTTPException(401, "Please sign in again.")
    await db.execute(delete(Session).where(Session.user_id == user.id))
    record(db, user.id, "password_change")
    await db.commit()


async def change_role(db: AsyncSession, email: str, role: Role) -> None:
    user = await db.scalar(select(User).where(User.email == email.lower()))
    if not user:
        raise ValueError("Account not found")
    record(
        db,
        user.id,
        "role_change",
        actor="local_operator",
        previous=user.role.value,
        role=role.value,
    )
    user.role = role
    user.updated_at = utc_now()
    await db.execute(delete(Session).where(Session.user_id == user.id))
    await db.commit()
