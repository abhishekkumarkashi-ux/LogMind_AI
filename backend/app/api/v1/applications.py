from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Security
from fastapi.security import APIKeyHeader
from sqlalchemy import select

from app.api.dependencies import CurrentUser, Database, require_roles
from app.api.v1.auth import WRITE_SCHEMA
from app.models.applications import ApiKey, Application, Service
from app.models.auth import Role, User
from app.schemas.applications import (
    ApplicationCreate,
    ApplicationPatch,
    AppView,
    Heartbeat,
    KeyCreate,
    KeyIssued,
    KeyView,
    Lifetime,
    Receipt,
    ServiceCreate,
    ServicePatch,
    ServiceView,
)
from app.services import applications as registry

router = APIRouter(prefix="/api/v1/applications", tags=["Applications"])
heartbeat_router = APIRouter(prefix="/api/v1", tags=["Heartbeat"])
Writer = Annotated[User, Depends(require_roles(Role.admin, Role.developer))]
Offset = Annotated[int, Query(ge=0, le=2147483647)]
ResourceId = Annotated[int, Path(gt=0, le=9223372036854775807)]
PAGE = 20


async def owned_app(app_id: ResourceId, user: CurrentUser, db: Database) -> Application:
    return await registry.owned(db, user, app_id)


Owned = Annotated[Application, Depends(owned_app)]


@router.get("", response_model=list[AppView])
async def applications(
    user: CurrentUser, db: Database, offset: Offset = 0
) -> Sequence[Application]:
    return (
        await db.scalars(
            select(Application)
            .where(Application.owner_id == user.id)
            .order_by(Application.id.desc())
            .offset(offset)
            .limit(PAGE)
        )
    ).all()


@router.post("", response_model=AppView, status_code=201, openapi_extra=WRITE_SCHEMA)
async def register(data: ApplicationCreate, user: Writer, db: Database) -> Application:
    app = Application(owner_id=user.id, **data.model_dump())
    db.add(app)
    await registry.save(db, user, app, "register_application")
    return app


@router.get("/{app_id}", response_model=AppView)
async def details(app: Owned) -> Application:
    return app


@router.patch("/{app_id}", response_model=AppView, openapi_extra=WRITE_SCHEMA)
async def update_app(app: Owned, data: ApplicationPatch, user: Writer, db: Database) -> Application:
    await registry.edit(db, user, app, data)
    return app


@router.delete("/{app_id}", status_code=204, openapi_extra=WRITE_SCHEMA)
async def remove_app(app: Owned, user: Writer, db: Database) -> None:
    from sqlalchemy import update

    from app.models.reports import ReportSchedule

    await db.execute(
        update(ReportSchedule)
        .where(ReportSchedule.owner_id == user.id, ReportSchedule.application_id.is_(None))
        .values(snapshot=None, snapshot_at=None)
    )
    await db.delete(app)
    await registry.save(db, user, app, "delete_application")


@router.get("/{app_id}/services", response_model=list[ServiceView])
async def list_services(app: Owned, db: Database, offset: Offset = 0) -> Sequence[Service]:
    return (
        await db.scalars(
            select(Service)
            .where(Service.application_id == app.id)
            .order_by(Service.id.desc())
            .offset(offset)
            .limit(PAGE)
        )
    ).all()


@router.post(
    "/{app_id}/services", response_model=ServiceView, status_code=201, openapi_extra=WRITE_SCHEMA
)
async def add_service(app: Owned, user: Writer, data: ServiceCreate, db: Database) -> Service:
    item = Service(application_id=app.id, **data.model_dump())
    db.add(item)
    await registry.save(db, user, item, "register_service")
    return item


@router.get("/{app_id}/services/{service_id}", response_model=ServiceView)
async def get_service(app: Owned, service_id: ResourceId, db: Database) -> Service:
    return await registry.service(db, app.id, service_id)


@router.patch(
    "/{app_id}/services/{service_id}", response_model=ServiceView, openapi_extra=WRITE_SCHEMA
)
async def update_service(
    app: Owned, service_id: ResourceId, user: Writer, data: ServicePatch, db: Database
) -> Service:
    item = await registry.service(db, app.id, service_id)
    await registry.edit(db, user, item, data)
    return item


@router.delete("/{app_id}/services/{service_id}", status_code=204, openapi_extra=WRITE_SCHEMA)
async def remove_service(app: Owned, service_id: ResourceId, user: Writer, db: Database) -> None:
    item = await registry.service(db, app.id, service_id)
    await db.delete(item)
    await registry.save(db, user, item, "delete_service")


@router.get("/{app_id}/keys", response_model=list[KeyView])
async def keys(app: Owned, db: Database, offset: Offset = 0) -> Sequence[ApiKey]:
    return (
        await db.scalars(
            select(ApiKey)
            .where(ApiKey.application_id == app.id)
            .order_by(ApiKey.id.desc())
            .offset(offset)
            .limit(PAGE)
        )
    ).all()


@router.post(
    "/{app_id}/keys", response_model=KeyIssued, status_code=201, openapi_extra=WRITE_SCHEMA
)
async def generate(app: Owned, user: Writer, data: KeyCreate, db: Database) -> KeyIssued:
    return await registry.issue(db, user, app.id, data.key_name, data.expires_in_days)


@router.delete("/{app_id}/keys/{key_id}", status_code=204, openapi_extra=WRITE_SCHEMA)
async def revoke(app: Owned, key_id: ResourceId, user: Writer, db: Database) -> None:
    item = await registry.revoke(db, app.id, key_id)
    await registry.save(db, user, item, "revoke_key")


@router.post(
    "/{app_id}/keys/{key_id}/rotate",
    response_model=KeyIssued,
    status_code=201,
    openapi_extra=WRITE_SCHEMA,
)
async def rotate(
    app: Owned, key_id: ResourceId, user: Writer, data: Lifetime, db: Database
) -> KeyIssued:
    old = await registry.revoke(db, app.id, key_id, rotating=True)
    return await registry.issue(db, user, app.id, old.key_name, data.expires_in_days, key_id)


@heartbeat_router.post("/heartbeat")
async def heartbeat(
    data: Heartbeat,
    db: Database,
    token: Annotated[str | None, Security(APIKeyHeader(name="X-API-Key", auto_error=False))],
) -> Receipt:
    return await registry.heartbeat(db, token, data.service)
