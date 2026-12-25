from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, Database
from app.api.v1.applications import ResourceId, Writer
from app.api.v1.auth import WRITE_SCHEMA
from app.api.v1.logs import BoundedId
from app.core.security import utc_now
from app.models.alerts import Alert, AlertEvent, AlertRule
from app.models.applications import Application
from app.models.auth import AuditLog
from app.schemas.alerts import AlertView, EventView, RuleInput, RuleView
from app.services.alerts import active, evaluate, notify, record, resolve
from app.services.applications import owned

router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts"])


def scoped(model, user, application_id=None):
    query = select(model).join(Application).where(Application.owner_id == user.id)
    if application_id is not None:
        query = query.where(Application.id == application_id)
    return query


async def save(db, request, user, item, action):
    try:
        db.add(
            AuditLog(
                user_id=user.id,
                entity_id=item.id,
                entity_type=item.__tablename__,
                action=action,
                timestamp=utc_now(),
            )
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Conflicting alert update or duplicate rule name.") from exc
    notify(request.app.state.streams, item.application_id)


@router.get("/rules", response_model=list[RuleView])
async def rules(db: Database, user: CurrentUser, application_id: BoundedId):
    await owned(db, user, application_id)
    return (
        await db.scalars(scoped(AlertRule, user, application_id).order_by(AlertRule.id.desc()))
    ).all()


@router.post("/rules", response_model=RuleView, status_code=201, openapi_extra=WRITE_SCHEMA)
async def create(data: RuleInput, db: Database, user: Writer, request: Request):
    async with request.app.state.monitor.lock:
        await owned(db, user, data.application_id)
        count = await db.scalar(
            select(func.count())
            .select_from(AlertRule)
            .where(AlertRule.application_id == data.application_id)
        )
        if count >= 50:
            raise HTTPException(409, "Rule limit reached (50 per application).")
        rule = AlertRule(**data.model_dump())
        db.add(rule)
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            raise HTTPException(409, "Rule name already in use.") from exc
        await evaluate(db, rule, utc_now())
        await save(db, request, user, rule, "create_rule")
        return rule


@router.patch("/rules/{rule_id}", response_model=RuleView, openapi_extra=WRITE_SCHEMA)
async def edit(rule_id: ResourceId, data: RuleInput, db: Database, user: Writer, request: Request):
    async with request.app.state.monitor.lock:
        rule = await db.scalar(
            scoped(AlertRule, user, data.application_id).where(AlertRule.id == rule_id)
        )
        if not rule:
            raise HTTPException(404, "Rule not found.")
        changed = any(getattr(rule, k) != v for k, v in data.model_dump().items())
        if not changed:
            return rule
        current = await active(db, rule)
        if current and data.enabled:
            raise HTTPException(409, "Resolve the active alert or disable the rule before editing.")
        if current:
            resolve(db, current, utc_now(), "DISABLED")
        for key, value in data.model_dump().items():
            setattr(rule, key, value)
        rule.in_breach = False
        await save(db, request, user, rule, "edit_rule")
        return rule


@router.get("/events", response_model=list[EventView])
async def events(
    db: Database,
    user: CurrentUser,
    application_id: BoundedId | None = None,
    after_id: Annotated[int, Query(ge=0, le=9223372036854775807)] | None = None,
    before_id: BoundedId | None = None,
    alert_id: BoundedId | None = None,
):
    query = scoped(AlertEvent, user, application_id)
    if alert_id:
        query = query.where(AlertEvent.alert_id == alert_id)
    if before_id:
        query = query.where(AlertEvent.id < before_id)
    if after_id is not None:
        query = query.where(AlertEvent.id > after_id).order_by(AlertEvent.id)
    else:
        query = query.order_by(AlertEvent.id.desc())
    return (await db.scalars(query.limit(50))).all()


@router.get("/summary")
async def summary(
    request: Request, db: Database, user: CurrentUser, application_id: BoundedId | None = None
):
    query = scoped(Alert, user, application_id).where(Alert.status != "RESOLVED")
    count = await db.scalar(select(func.count()).select_from(query.subquery()))
    latest = await db.scalar(
        scoped(AlertEvent, user, application_id).order_by(AlertEvent.id.desc()).limit(1)
    )
    return {
        "active": count,
        "latest": EventView.model_validate(latest) if latest else None,
        "degraded": request.app.state.monitor.degraded,
    }


@router.get("", response_model=list[AlertView])
async def alerts(
    db: Database,
    user: CurrentUser,
    application_id: BoundedId | None = None,
    history: bool = False,
    before_id: BoundedId | None = None,
):
    query = scoped(Alert, user, application_id)
    if not history:
        query = query.where(Alert.status != "RESOLVED")
    if before_id:
        query = query.where(Alert.id < before_id)
    return (await db.scalars(query.order_by(Alert.id.desc()).limit(50))).all()


@router.patch("/{alert_id}/{action}", response_model=AlertView, openapi_extra=WRITE_SCHEMA)
async def transition(
    alert_id: ResourceId,
    action: Literal["acknowledge", "investigate", "resolve"],
    request: Request,
    user: Writer,
    db: Database,
):
    async with request.app.state.monitor.lock:
        item = await db.scalar(scoped(Alert, user).where(Alert.id == alert_id))
        if not item:
            raise HTTPException(404, "Alert not found.")
        now = utc_now()
        if action == "resolve" and item.status != "RESOLVED":
            resolve(db, item, now, "RESOLVED")
        elif action == "acknowledge" and item.status == "OPEN":
            item.status = "ACKNOWLEDGED"
            item.acknowledged_at = now
            record(db, item, item.status, now, item.message)
        elif action == "investigate" and item.status == "ACKNOWLEDGED":
            item.status = "INVESTIGATING"
            record(db, item, item.status, now, item.message)
        else:
            raise HTTPException(
                409, "Invalid alert transition. Refresh and check its current status."
            )
        await save(db, request, user, item, "alert_" + action)
        return item
