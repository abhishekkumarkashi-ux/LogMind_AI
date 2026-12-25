from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.api.dependencies import CurrentUser, Database
from app.api.v1.auth import WRITE_SCHEMA
from app.core.security import utc_now
from app.models.alerts import Alert
from app.models.applications import Application
from app.models.auth import AuditLog
from app.models.incidents import Incident
from app.models.logs import Log
from app.models.ml import Anomaly
from app.schemas.applications import Input
from app.services.applications import owned
from app.services.assistant import (
    Document,
    clean_plain,
    has_adversarial_text,
    rank_documents,
)
from app.services.log_processing import redact

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])


class AssistantQuery(Input):
    question: str = Field(min_length=2, max_length=500)
    application_id: int | None = Field(default=None, gt=0, le=9223372036854775807)
    consent: bool = False
    mode: Literal["offline", "external"] = "offline"
    allow_fallback: bool = True
    limit: int = Field(default=6, ge=1, le=10)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        cleaned = clean_plain(value, 500)
        if len(cleaned) < 2:
            raise ValueError("Enter a question of at least 2 characters.")
        return cleaned


class Citation(BaseModel):
    citation_id: str
    kind: Literal["log", "incident", "alert", "anomaly"]
    ref_id: int
    application_id: int
    title: str
    snippet: str
    timestamp: str
    score: float
    verified: bool
    flagged: bool
    url: str


class AssistantReply(BaseModel):
    mode: Literal["offline", "offline_fallback"]
    provider_status: Literal["local_only", "unavailable"]
    answer: str
    warnings: list[str]
    corpus_size: int
    citations: list[Citation]


def source_url(kind: str, app_id: int) -> str:
    return {
        "log": f"/logs?application_id={app_id}",
        "incident": f"/incidents?application_id={app_id}",
        "alert": f"/alerts?application_id={app_id}",
        "anomaly": f"/ml?application_id={app_id}",
    }[kind]


async def gather_corpus(db: Database, owner_id: int, app_id: int | None) -> list[Document]:
    app_filter = Application.owner_id == owner_id
    if app_id is not None:
        app_filter = app_filter & (Application.id == app_id)

    docs: list[Document] = []

    incidents = (
        await db.scalars(
            select(Incident)
            .join(Application, Application.id == Incident.application_id)
            .where(app_filter)
            .order_by(Incident.solution_verified.desc(), Incident.id.desc())
            .limit(100)
        )
    ).all()
    for inc in incidents:
        parts = [inc.summary or "", inc.root_cause or "", inc.resolution or ""]
        docs.append(
            Document(
                kind="incident",
                ref_id=inc.id,
                application_id=inc.application_id,
                timestamp=inc.updated_at.isoformat() + "Z",
                title=inc.title,
                text=" ".join(p for p in parts if p),
                verified=bool(inc.solution_verified),
            )
        )

    alerts = (
        await db.scalars(
            select(Alert)
            .join(Application, Application.id == Alert.application_id)
            .where(app_filter)
            .order_by(Alert.id.desc())
            .limit(100)
        )
    ).all()
    for alert in alerts:
        docs.append(
            Document(
                kind="alert",
                ref_id=alert.id,
                application_id=alert.application_id,
                timestamp=alert.triggered_at.isoformat() + "Z",
                title=f"{alert.severity} alert ({alert.status})",
                text=alert.message,
            )
        )

    anomalies = (
        await db.scalars(
            select(Anomaly)
            .join(Application, Application.id == Anomaly.application_id)
            .where(app_filter)
            .order_by(Anomaly.id.desc())
            .limit(100)
        )
    ).all()
    for item in anomalies:
        devs = ", ".join(
            d.get("feature", "").replace("_", " ") for d in item.evidence_json.get("deviations", [])
        )
        docs.append(
            Document(
                kind="anomaly",
                ref_id=item.id,
                application_id=item.application_id,
                timestamp=item.window_start.isoformat() + "Z",
                title=item.description,
                text=f"{item.severity} anomaly score {item.anomaly_score:.3f} {devs}",
            )
        )

    logs = (
        await db.scalars(
            select(Log)
            .join(Application, Application.id == Log.application_id)
            .where(app_filter)
            .order_by(Log.id.desc())
            .limit(400)
        )
    ).all()
    for log in logs:
        label = f"{log.level}"
        if log.service:
            label += f" · {log.service}"
        if log.status_code:
            label += f" · HTTP {log.status_code}"
        text = " ".join(p for p in [log.message, log.error_type or ""] if p)
        docs.append(
            Document(
                kind="log",
                ref_id=log.id,
                application_id=log.application_id,
                timestamp=log.timestamp.isoformat() + "Z",
                title=label,
                text=text,
            )
        )
    return docs


@router.post("/query", response_model=AssistantReply, openapi_extra=WRITE_SCHEMA)
async def query(data: AssistantQuery, db: Database, user: CurrentUser):
    if not data.consent:
        raise HTTPException(
            422,
            "Explicit consent is required to search your scoped logs, alerts, "
            "anomalies, and incidents.",
        )
    if data.application_id is not None:
        await owned(db, user, data.application_id)

    warnings: list[str] = []
    mode: Literal["offline", "offline_fallback"] = "offline"
    provider_status: Literal["local_only", "unavailable"] = "local_only"

    if data.mode == "external":
        if not data.allow_fallback:
            raise HTTPException(
                503,
                "External AI provider is unavailable or disabled in this local instance.",
            )
        mode = "offline_fallback"
        provider_status = "unavailable"
        warnings.append(
            "External AI provider is unavailable; answered offline using local TF-IDF retrieval."
        )

    if has_adversarial_text(data.question):
        warnings.append(
            "Potential prompt-injection or unsafe instruction pattern detected in question; "
            "treated strictly as search keywords."
        )

    docs = await gather_corpus(db, user.id, data.application_id)
    matches = rank_documents(data.question, docs, limit=data.limit)

    citations: list[Citation] = []
    flagged_count = 0
    for idx, (doc, score) in enumerate(matches, 1):
        raw = doc.text or doc.title
        flagged = has_adversarial_text(doc.title) or has_adversarial_text(raw)
        if flagged:
            flagged_count += 1
        snippet = clean_plain(redact(raw), 320)
        title = clean_plain(redact(doc.title), 140)
        citations.append(
            Citation(
                citation_id=f"C{idx}",
                kind=doc.kind,  # type: ignore[arg-type]
                ref_id=doc.ref_id,
                application_id=doc.application_id,
                title=title,
                snippet=snippet,
                timestamp=doc.timestamp,
                score=score,
                verified=doc.verified,
                flagged=flagged,
                url=source_url(doc.kind, doc.application_id),
            )
        )

    if flagged_count:
        warnings.append(
            f"{flagged_count} retrieved item(s) contained instruction-like text and "
            "were treated strictly as untrusted data."
        )

    if not citations:
        answer = (
            f"Searched {len(docs)} scoped record(s) offline with TF-IDF and found no matching "
            "evidence. Try broader keywords or confirm logs, alerts, or incidents exist in "
            "the selected scope."
        )
    else:
        summary_lines = [
            f"Found {len(citations)} relevant record(s) across {len(docs)} scoped entries:"
        ]
        for c in citations:
            tag = " [human-verified solution]" if c.verified else ""
            warn = " [untrusted text flagged]" if c.flagged else ""
            summary_lines.append(
                f"- [{c.citation_id}] {c.kind.upper()} #{c.ref_id}{tag}{warn}: "
                f"{c.title} — {c.snippet[:160]}"
            )
        answer = "\n".join(summary_lines)

    db.add(
        AuditLog(
            user_id=user.id,
            entity_type="assistant",
            entity_id=data.application_id,
            action="assistant_query",
            timestamp=utc_now(),
        )
    )
    await db.commit()

    return AssistantReply(
        mode=mode,
        provider_status=provider_status,
        answer=answer,
        warnings=warnings,
        corpus_size=len(docs),
        citations=citations,
    )
