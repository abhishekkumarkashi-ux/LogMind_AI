from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import CurrentUser, Database
from app.api.v1.applications import ResourceId, Writer
from app.api.v1.auth import WRITE_SCHEMA
from app.api.v1.logs import BoundedId
from app.core.security import utc_now
from app.models.applications import Service
from app.models.auth import AuditLog, User
from app.models.incidents import Incident, IncidentEvent, IncidentEvidence
from app.schemas.incidents import (
    EvidenceInput,
    EvidenceView,
    IncidentCreate,
    IncidentDetail,
    IncidentEventView,
    IncidentTransition,
    IncidentUpdate,
    IncidentView,
    VerifySolution,
)
from app.services.applications import owned
from app.services.incidents import (
    check_service,
    clean_text,
    notify_incidents,
    record_event,
    resolve_evidence,
    scoped,
)

router = APIRouter(prefix="/api/v1/incidents", tags=["Incidents"])

TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"investigate", "mitigate", "resolve"},
    "INVESTIGATING": {"mitigate", "resolve"},
    "MITIGATED": {"investigate", "resolve"},
    "RESOLVED": {"reopen"},
}
ACTION_STATE = {
    "investigate": ("INVESTIGATING", "INVESTIGATING"),
    "mitigate": ("MITIGATED", "MITIGATED"),
    "resolve": ("RESOLVED", "RESOLVED"),
    "reopen": ("OPEN", "REOPENED"),
}


async def commit_audit(db: Database, request: Request, user, incident: Incident, action: str):
    try:
        db.add(
            AuditLog(
                user_id=user.id,
                entity_id=incident.id,
                entity_type=incident.__tablename__,
                action=action,
                timestamp=utc_now(),
            )
        )
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Conflicting incident update or duplicate evidence.") from exc
    notify_incidents(request.app.state.streams, incident.application_id)


async def load_incident(db: Database, user, incident_id: int) -> Incident:
    item = await db.scalar(scoped(Incident, user).where(Incident.id == incident_id))
    if not item:
        raise HTTPException(404, "Incident not found.")
    return item


@router.get("/summary")
async def summary(db: Database, user: CurrentUser, application_id: BoundedId | None = None):
    base = scoped(Incident, user, application_id)
    active = await db.scalar(
        select(func.count()).select_from(base.where(Incident.status != "RESOLVED").subquery())
    )
    resolved = await db.scalar(
        select(func.count()).select_from(base.where(Incident.status == "RESOLVED").subquery())
    )
    verified = await db.scalar(
        select(func.count()).select_from(
            base.where(Incident.solution_verified.is_(True)).subquery()
        )
    )
    latest = await db.scalar(
        scoped(IncidentEvent, user, application_id).order_by(IncidentEvent.id.desc()).limit(1)
    )
    return {
        "active": active,
        "resolved": resolved,
        "verified": verified,
        "latest": IncidentEventView.model_validate(latest) if latest else None,
    }


@router.get("/events", response_model=list[IncidentEventView])
async def events(
    db: Database,
    user: CurrentUser,
    application_id: BoundedId | None = None,
    incident_id: BoundedId | None = None,
    after_id: Annotated[int, Query(ge=0, le=9223372036854775807)] | None = None,
    before_id: BoundedId | None = None,
):
    query = scoped(IncidentEvent, user, application_id)
    if incident_id:
        query = query.where(IncidentEvent.incident_id == incident_id)
    if before_id:
        query = query.where(IncidentEvent.id < before_id)
    if after_id is not None:
        query = query.where(IncidentEvent.id > after_id).order_by(IncidentEvent.id)
    else:
        query = query.order_by(IncidentEvent.id.desc())
    return (await db.scalars(query.limit(50))).all()


@router.get("", response_model=list[IncidentView])
async def list_incidents(
    db: Database,
    user: CurrentUser,
    application_id: BoundedId | None = None,
    status: Literal["ACTIVE", "OPEN", "INVESTIGATING", "MITIGATED", "RESOLVED", "ALL"] = "ACTIVE",
    verified_only: bool = False,
    before_id: BoundedId | None = None,
):
    query = scoped(Incident, user, application_id)
    if status == "ACTIVE":
        query = query.where(Incident.status != "RESOLVED")
    elif status != "ALL":
        query = query.where(Incident.status == status)
    if verified_only:
        query = query.where(Incident.solution_verified.is_(True))
    if before_id:
        query = query.where(Incident.id < before_id)
    return (await db.scalars(query.order_by(Incident.id.desc()).limit(50))).all()


@router.post("", response_model=IncidentDetail, status_code=201, openapi_extra=WRITE_SCHEMA)
async def create(data: IncidentCreate, db: Database, user: Writer, request: Request):
    await owned(db, user, data.application_id)
    await check_service(db, data.application_id, data.service_id)
    seen: set[tuple[str, int]] = set()
    resolved_items: list[tuple[EvidenceInput, dict]] = []
    for item in data.evidence:
        pair = (item.kind, item.ref_id)
        if pair in seen:
            continue
        seen.add(pair)
        snapshot = await resolve_evidence(db, data.application_id, item.kind, item.ref_id)
        resolved_items.append((item, snapshot))
    now = utc_now()
    incident = Incident(
        application_id=data.application_id,
        service_id=data.service_id,
        title=clean_text(data.title) or "",
        summary=clean_text(data.summary) or "",
        severity=data.severity,
        status="OPEN",
        solution_verified=False,
        created_by_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(incident)
    await db.flush()
    record_event(db, incident, "CREATED", f"Incident opened · {incident.title}", user.id)
    for item, snapshot in resolved_items:
        db.add(
            IncidentEvidence(
                incident_id=incident.id,
                application_id=incident.application_id,
                kind=item.kind,
                ref_id=item.ref_id,
                snapshot=snapshot,
                note=clean_text(item.note) or "",
                added_by_id=user.id,
                created_at=now,
            )
        )
        record_event(
            db,
            incident,
            "EVIDENCE_ADDED",
            f"Attached {item.kind} #{item.ref_id}",
            user.id,
        )
    await commit_audit(db, request, user, incident, "create_incident")
    return await build_detail(db, incident)


async def build_detail(db: Database, incident: Incident) -> IncidentDetail:
    service_name = None
    if incident.service_id:
        service_name = await db.scalar(
            select(Service.service_name).where(Service.id == incident.service_id)
        )
    verified_by_name = None
    if incident.verified_by_id:
        verified_by_name = await db.scalar(
            select(User.full_name).where(User.id == incident.verified_by_id)
        )
    evidence = (
        await db.scalars(
            select(IncidentEvidence)
            .where(IncidentEvidence.incident_id == incident.id)
            .order_by(IncidentEvidence.id)
        )
    ).all()
    history = (
        await db.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident.id)
            .order_by(IncidentEvent.id.desc())
            .limit(100)
        )
    ).all()
    base = IncidentView.model_validate(incident)
    return IncidentDetail(
        **base.model_dump(),
        service_name=service_name,
        verified_by_name=verified_by_name,
        evidence=[EvidenceView.model_validate(e) for e in evidence],
        events=[IncidentEventView.model_validate(ev) for ev in history],
    )


@router.get("/{incident_id}", response_model=IncidentDetail)
async def detail(incident_id: ResourceId, db: Database, user: CurrentUser):
    incident = await load_incident(db, user, incident_id)
    return await build_detail(db, incident)


@router.patch("/{incident_id}", response_model=IncidentDetail, openapi_extra=WRITE_SCHEMA)
async def update(
    incident_id: ResourceId, data: IncidentUpdate, db: Database, user: Writer, request: Request
):
    incident = await load_incident(db, user, incident_id)
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        return await build_detail(db, incident)
    if "service_id" in fields:
        await check_service(db, incident.application_id, fields["service_id"])
    changed = False
    solution_changed = False
    for key, value in fields.items():
        cleaned = clean_text(value) if isinstance(value, str) else value
        if getattr(incident, key) != cleaned:
            setattr(incident, key, cleaned)
            changed = True
            if key in ("root_cause", "resolution"):
                solution_changed = True
    if not changed:
        return await build_detail(db, incident)
    if solution_changed and incident.solution_verified:
        incident.solution_verified = False
        incident.verified_by_id = None
        incident.verified_at = None
    incident.updated_at = utc_now()
    note = "Incident details updated"
    if solution_changed:
        note += " (verification reset pending review)"
    record_event(db, incident, "UPDATED", note, user.id)
    await commit_audit(db, request, user, incident, "update_incident")
    return await build_detail(db, incident)


@router.post(
    "/{incident_id}/evidence",
    response_model=EvidenceView,
    status_code=201,
    openapi_extra=WRITE_SCHEMA,
)
async def add_evidence(
    incident_id: ResourceId, data: EvidenceInput, db: Database, user: Writer, request: Request
):
    incident = await load_incident(db, user, incident_id)
    snapshot = await resolve_evidence(db, incident.application_id, data.kind, data.ref_id)
    now = utc_now()
    evidence = IncidentEvidence(
        incident_id=incident.id,
        application_id=incident.application_id,
        kind=data.kind,
        ref_id=data.ref_id,
        snapshot=snapshot,
        note=clean_text(data.note) or "",
        added_by_id=user.id,
        created_at=now,
    )
    db.add(evidence)
    incident.updated_at = now
    msg = f"Attached {data.kind} #{data.ref_id}"
    if evidence.note:
        msg += f" · {evidence.note}"
    record_event(db, incident, "EVIDENCE_ADDED", msg, user.id)
    await commit_audit(db, request, user, incident, "attach_evidence")
    return evidence


@router.delete("/{incident_id}/evidence/{evidence_id}", status_code=204, openapi_extra=WRITE_SCHEMA)
async def remove_evidence(
    incident_id: ResourceId,
    evidence_id: ResourceId,
    db: Database,
    user: Writer,
    request: Request,
):
    incident = await load_incident(db, user, incident_id)
    evidence = await db.scalar(
        select(IncidentEvidence).where(
            IncidentEvidence.id == evidence_id, IncidentEvidence.incident_id == incident.id
        )
    )
    if not evidence:
        raise HTTPException(404, "Evidence item not found.")
    label = f"Removed {evidence.kind} #{evidence.ref_id}"
    await db.delete(evidence)
    incident.updated_at = utc_now()
    record_event(db, incident, "EVIDENCE_REMOVED", label, user.id)
    await commit_audit(db, request, user, incident, "remove_evidence")


@router.patch(
    "/{incident_id}/transition", response_model=IncidentDetail, openapi_extra=WRITE_SCHEMA
)
async def transition(
    incident_id: ResourceId,
    data: IncidentTransition,
    db: Database,
    user: Writer,
    request: Request,
):
    incident = await load_incident(db, user, incident_id)
    if data.action not in TRANSITIONS.get(incident.status, set()):
        raise HTTPException(
            409, "Invalid incident transition. Refresh and check its current status."
        )
    now = utc_now()
    if data.root_cause is not None:
        incident.root_cause = clean_text(data.root_cause)
    if data.resolution is not None:
        incident.resolution = clean_text(data.resolution)
    if data.action == "resolve" and not (incident.resolution or "").strip():
        raise HTTPException(422, "Provide a resolution summary before resolving this incident.")
    new_status, event_kind = ACTION_STATE[data.action]
    incident.status = new_status
    incident.updated_at = now
    if data.action == "resolve":
        incident.resolved_at = now
    elif data.action == "reopen":
        incident.resolved_at = None
        incident.solution_verified = False
        incident.verified_by_id = None
        incident.verified_at = None
    msg = f"Status changed to {event_kind}"
    if data.note:
        msg += f" · {data.note}"
    elif data.action == "resolve" and incident.resolution:
        msg += f" · {incident.resolution}"
    record_event(db, incident, event_kind, msg, user.id)
    await commit_audit(db, request, user, incident, "incident_" + data.action)
    return await build_detail(db, incident)


@router.post("/{incident_id}/verify", response_model=IncidentDetail, openapi_extra=WRITE_SCHEMA)
async def verify(
    incident_id: ResourceId, data: VerifySolution, db: Database, user: Writer, request: Request
):
    incident = await load_incident(db, user, incident_id)
    if incident.status != "RESOLVED":
        raise HTTPException(409, "Resolve the incident before verifying its solution.")
    if data.root_cause is not None:
        incident.root_cause = clean_text(data.root_cause)
    if data.resolution is not None:
        incident.resolution = clean_text(data.resolution)
    if not (incident.resolution or "").strip():
        raise HTTPException(422, "A resolution summary is required before verification.")
    now = utc_now()
    incident.solution_verified = True
    incident.verified_by_id = user.id
    incident.verified_at = now
    incident.updated_at = now
    record_event(
        db,
        incident,
        "SOLUTION_VERIFIED",
        f"Solution verified by {user.full_name}",
        user.id,
    )
    await commit_audit(db, request, user, incident, "verify_incident_solution")
    return await build_detail(db, incident)
