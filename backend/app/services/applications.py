import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import digest, utc_now
from app.models.applications import ApiKey, Application, Service
from app.models.auth import AuditLog, Role, User
from app.schemas.applications import Changes, KeyIssued, KeyView, Receipt


async def owned(db: AsyncSession, user: User, app_id: int) -> Application:
    app = await db.scalar(
        select(Application).where(Application.id == app_id, Application.owner_id == user.id)
    )
    if not app:
        raise HTTPException(404, "Application not found.")
    return app


async def service(db: AsyncSession, app_id: int, service_id: int) -> Service:
    item = await db.scalar(
        select(Service).where(Service.application_id == app_id, Service.id == service_id)
    )
    if not item:
        raise HTTPException(404, "Service not found.")
    return item


async def save(
    db: AsyncSession, user: User, item: Application | Service | ApiKey, action: str, **details: int
) -> None:
    try:
        await db.flush()
        db.add(
            AuditLog(
                user_id=user.id,
                entity_type=item.__tablename__,
                entity_id=item.id,
                action=action,
                timestamp=utc_now(),
                details=details,
            )
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Name already in use or parent no longer exists.") from exc


async def edit(db: AsyncSession, user: User, item: Application | Service, data: Changes) -> None:
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    if isinstance(item, Application):
        item.updated_at = utc_now()
    await save(db, user, item, "update_" + item.__tablename__)


async def revoke(db: AsyncSession, app_id: int, key_id: int, rotating: bool = False) -> ApiKey:
    now = utc_now()
    conditions = [ApiKey.application_id == app_id, ApiKey.id == key_id, ApiKey.revoked_at.is_(None)]
    if rotating:
        conditions.append(ApiKey.expires_at > now)
    # A conditional write lets only one concurrent rotation claim this key.
    item = await db.scalar(
        update(ApiKey).where(*conditions).values(revoked_at=now).returning(ApiKey)
    )
    if not item:
        raise HTTPException(404, "Key not found or no longer available.")
    return item


async def issue(
    db: AsyncSession, user: User, app_id: int, name: str, days: int, previous: int | None = None
) -> KeyIssued:
    token = "lm_" + secrets.token_urlsafe(32)
    item = ApiKey(
        application_id=app_id,
        key_name=name,
        key_prefix=token[:11],
        key_hash=digest(token),
        expires_at=utc_now() + timedelta(days=days),
    )
    db.add(item)
    if previous is None:
        await save(db, user, item, "issue_key")
    else:
        await save(db, user, item, "rotate_key", previous_id=previous)
    return KeyIssued(**KeyView.model_validate(item).model_dump(), api_key=token)


async def authorize_key(db: AsyncSession, token: str | None) -> int:
    if not token or not token.startswith("lm_") or len(token) != 46:
        raise HTTPException(401, "Invalid API key.")
    now = utc_now()
    writable = (
        select(Application.id)
        .join(User)
        .where(
            Application.id == ApiKey.application_id,
            User.is_active.is_(True),
            User.role.in_([Role.admin, Role.developer]),
        )
        .correlate(ApiKey)
        .exists()
    )
    app_id = await db.scalar(
        update(ApiKey)
        .where(
            ApiKey.key_hash == digest(token),
            ApiKey.revoked_at.is_(None),
            ApiKey.expires_at > now,
            writable,
        )
        .values(last_used_at=now)
        .returning(ApiKey.application_id)
    )
    if app_id is None:
        raise HTTPException(401, "Invalid API key.")
    return app_id


async def heartbeat(db: AsyncSession, token: str | None, name: str | None) -> Receipt:
    app_id = await authorize_key(db, token)
    now = utc_now()
    service_id = None
    if name is not None:
        service_id = await db.scalar(
            update(Service)
            .where(Service.application_id == app_id, Service.service_name == name)
            .values(last_seen_at=now)
            .returning(Service.id)
        )
        if service_id is None:
            raise HTTPException(404, "Register this service before sending a heartbeat.")
    await db.execute(update(Application).where(Application.id == app_id).values(last_seen_at=now))
    await db.commit()
    return Receipt(application_id=app_id, service_id=service_id, received_at=now)
