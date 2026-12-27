"""Scoped report aggregation and pure-Python JSON/CSV/PDF serializers."""

import csv
import io
import json
import textwrap
from datetime import UTC, date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.models.alerts import Alert
from app.models.applications import Application
from app.models.incidents import Incident
from app.models.logs import Log
from app.models.ml import Anomaly
from app.services.analytics import ERROR, latency_p95

IST = timezone(timedelta(hours=5, minutes=30))
PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}


def safe_csv(value: object) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def next_period_start(now_utc: datetime, period: str) -> datetime:
    """Return the next IST-aligned schedule boundary as naive UTC."""
    local = now_utc.replace(tzinfo=UTC).astimezone(IST)
    today = local.date()
    if period == "daily":
        target = today + timedelta(days=1)
    elif period == "weekly":
        days_ahead = 7 - today.weekday()
        target = today + timedelta(days=days_ahead)
    elif period == "monthly":
        if today.month == 12:
            target = date(today.year + 1, 1, 1)
        else:
            target = date(today.year, today.month + 1, 1)
    else:
        raise ValueError("Unsupported schedule period.")
    local_dt = datetime(target.year, target.month, target.day, 0, 0, tzinfo=IST)
    return local_dt.astimezone(UTC).replace(tzinfo=None)


def resolve_range(
    period: str | None, start: date | None, end: date | None, now_utc: datetime
) -> tuple[date, date, datetime, datetime]:
    today_ist = now_utc.replace(tzinfo=UTC).astimezone(IST).date()
    if start is not None or end is not None:
        if start is None or end is None:
            raise HTTPException(422, "Provide both start and end dates.")
        if start.year < 1970 or end == date.max:
            raise HTTPException(422, "Choose dates from 1970 through 9999-12-30.")
        if start > end:
            raise HTTPException(422, "Start date must be on or before end date.")
        if (end - start).days >= 366:
            raise HTTPException(422, "Choose a date range of at most 366 days.")
        s_date, e_date = start, end
    else:
        chosen = period or "weekly"
        if chosen not in PERIOD_DAYS:
            raise HTTPException(422, "Choose daily, weekly, or monthly period.")
        days = PERIOD_DAYS[chosen]
        e_date = today_ist
        s_date = today_ist - timedelta(days=days - 1)
    start_utc = (
        datetime(s_date.year, s_date.month, s_date.day, tzinfo=IST)
        .astimezone(UTC)
        .replace(tzinfo=None)
    )
    end_utc = (
        (datetime(e_date.year, e_date.month, e_date.day, tzinfo=IST) + timedelta(days=1))
        .astimezone(UTC)
        .replace(tzinfo=None)
    )
    return s_date, e_date, start_utc, end_utc


async def build_report(
    db: AsyncSession,
    owner_id: int,
    app_id: int | None,
    period: str | None,
    start: date | None,
    end: date | None,
) -> dict:
    now = utc_now()
    s_date, e_date, start_utc, end_utc = resolve_range(period, start, end, now)

    app_query = select(Application).where(Application.owner_id == owner_id)
    if app_id is not None:
        app_query = app_query.where(Application.id == app_id)
    apps = (await db.scalars(app_query.order_by(Application.name, Application.id))).all()
    if app_id is not None and not apps:
        raise HTTPException(404, "Application not found.")
    app_ids = [a.id for a in apps]

    if not app_ids:
        return {
            "generated_at": now.isoformat() + "Z",
            "period": "custom" if start else (period or "weekly"),
            "start": s_date.isoformat(),
            "end": e_date.isoformat(),
            "application_id": app_id,
            "scope_label": "All applications" if app_id is None else "Selected application",
            "logs": {
                "total": 0,
                "errors": 0,
                "warnings": 0,
                "critical": 0,
                "error_rate": None,
                "average_ms": None,
                "p95_ms": None,
            },
            "alerts": {"in_period": 0, "open_now": 0, "resolved_in_period": 0},
            "anomalies": {"in_period": 0, "high_severity": 0},
            "incidents": {
                "in_period": 0,
                "open_now": 0,
                "resolved_in_period": 0,
                "verified_solutions": 0,
            },
            "top_errors": [],
            "applications": [],
        }

    log_scope = (
        Log.application_id.in_(app_ids),
        Log.timestamp >= start_utc,
        Log.timestamp < end_utc,
    )
    row = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(ERROR),
                func.count().filter(Log.level == "WARNING"),
                func.count().filter(Log.level == "CRITICAL"),
                func.avg(Log.response_time_ms),
                func.count(Log.response_time_ms),
            ).where(*log_scope)
        )
    ).one()
    total, errors, warnings, critical, avg_ms, samples = row
    p95 = await latency_p95(db, log_scope, samples)

    top_rows = (
        await db.execute(
            select(Log.fingerprint, func.count(), func.max(Log.message))
            .where(*log_scope, ERROR, Log.fingerprint.is_not(None))
            .group_by(Log.fingerprint)
            .order_by(func.count().desc(), Log.fingerprint)
            .limit(5)
        )
    ).all()
    top_errors = [
        {"fingerprint": fp, "count": cnt, "message": (msg or "")[:140]} for fp, cnt, msg in top_rows
    ]

    alerts_in_period = await db.scalar(
        select(func.count())
        .select_from(Alert)
        .where(
            Alert.application_id.in_(app_ids),
            Alert.triggered_at >= start_utc,
            Alert.triggered_at < end_utc,
        )
    )
    alerts_open_now = await db.scalar(
        select(func.count())
        .select_from(Alert)
        .where(Alert.application_id.in_(app_ids), Alert.status != "RESOLVED")
    )
    alerts_resolved = await db.scalar(
        select(func.count())
        .select_from(Alert)
        .where(
            Alert.application_id.in_(app_ids),
            Alert.resolved_at.is_not(None),
            Alert.resolved_at >= start_utc,
            Alert.resolved_at < end_utc,
        )
    )

    anomalies_in_period = await db.scalar(
        select(func.count())
        .select_from(Anomaly)
        .where(
            Anomaly.application_id.in_(app_ids),
            Anomaly.detected_at >= start_utc,
            Anomaly.detected_at < end_utc,
        )
    )
    anomalies_high = await db.scalar(
        select(func.count())
        .select_from(Anomaly)
        .where(
            Anomaly.application_id.in_(app_ids),
            Anomaly.detected_at >= start_utc,
            Anomaly.detected_at < end_utc,
            Anomaly.severity == "HIGH",
        )
    )

    incidents_in_period = await db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(
            Incident.application_id.in_(app_ids),
            Incident.created_at >= start_utc,
            Incident.created_at < end_utc,
        )
    )
    incidents_open_now = await db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(Incident.application_id.in_(app_ids), Incident.status != "RESOLVED")
    )
    incidents_resolved = await db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(
            Incident.application_id.in_(app_ids),
            Incident.resolved_at.is_not(None),
            Incident.resolved_at >= start_utc,
            Incident.resolved_at < end_utc,
        )
    )
    incidents_verified = await db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(
            Incident.application_id.in_(app_ids),
            Incident.solution_verified.is_(True),
            Incident.verified_at >= start_utc,
            Incident.verified_at < end_utc,
        )
    )

    app_stats_rows = (
        await db.execute(
            select(
                Log.application_id,
                func.count(),
                func.count().filter(ERROR),
            )
            .where(*log_scope)
            .group_by(Log.application_id)
        )
    ).all()
    stat_map = {aid: (c, e) for aid, c, e in app_stats_rows}
    app_list = [
        {
            "id": a.id,
            "name": a.name,
            "environment": a.environment,
            "status": a.status,
            "logs": stat_map.get(a.id, (0, 0))[0],
            "errors": stat_map.get(a.id, (0, 0))[1],
        }
        for a in apps
    ]

    scope_label = (
        "All applications" if app_id is None else f"{apps[0].name} ({apps[0].environment})"
    )
    return {
        "generated_at": now.isoformat() + "Z",
        "period": "custom" if (start is not None or end is not None) else (period or "weekly"),
        "start": s_date.isoformat(),
        "end": e_date.isoformat(),
        "application_id": app_id,
        "scope_label": scope_label,
        "logs": {
            "total": total,
            "errors": errors,
            "warnings": warnings,
            "critical": critical,
            "error_rate": round(100.0 * errors / total, 2) if total else None,
            "average_ms": round(avg_ms, 2) if avg_ms is not None else None,
            "p95_ms": p95,
        },
        "alerts": {
            "in_period": alerts_in_period,
            "open_now": alerts_open_now,
            "resolved_in_period": alerts_resolved,
        },
        "anomalies": {
            "in_period": anomalies_in_period,
            "high_severity": anomalies_high,
        },
        "incidents": {
            "in_period": incidents_in_period,
            "open_now": incidents_open_now,
            "resolved_in_period": incidents_resolved,
            "verified_solutions": incidents_verified,
        },
        "top_errors": top_errors,
        "applications": app_list,
    }


def render_json(report: dict) -> bytes:
    return (json.dumps(report, indent=2) + "\n").encode("utf-8")


def render_csv(report: dict) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["section", "name", "value", "detail"])
    writer.writerow(["meta", "scope", safe_csv(report["scope_label"]), ""])
    writer.writerow(
        ["meta", "period", safe_csv(report["period"]), f"{report['start']}..{report['end']} IST"]
    )
    writer.writerow(["meta", "generated_at", safe_csv(report["generated_at"]), ""])
    for section in ("logs", "alerts", "anomalies", "incidents"):
        for key, value in report[section].items():
            writer.writerow([section, key, safe_csv(value), ""])
    for app in report["applications"]:
        writer.writerow(
            [
                "application",
                safe_csv(f"{app['name']} ({app['environment']})"),
                app["logs"],
                safe_csv(f"errors={app['errors']}; status={app['status']}"),
            ]
        )
    for err in report["top_errors"]:
        writer.writerow(
            ["top_error", safe_csv(err["fingerprint"]), err["count"], safe_csv(err["message"])]
        )
    return buf.getvalue().encode("utf-8")


def _pdf_escape(text: str) -> bytes:
    clean = "".join(ch if ch.isprintable() else " " for ch in text)
    return (
        clean.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .encode("cp1252", errors="backslashreplace")
    )


def render_pdf(report: dict) -> bytes:
    """Emit a standards-compliant PDF 1.4 report using built-in Type1 Helvetica fonts."""
    lines: list[tuple[bool, str]] = [
        (True, f"LogMind AI - Observability Report ({report['start']} to {report['end']} IST)"),
        (False, f"Scope: {report['scope_label']} | Generated: {report['generated_at']}"),
        (False, ""),
        (True, "Summary"),
        (
            False,
            f"Logs: {report['logs']['total']} total, {report['logs']['errors']} errors, "
            f"{report['logs']['warnings']} warnings, {report['logs']['critical']} critical",
        ),
        (
            False,
            f"Error rate: {report['logs']['error_rate']}% | "
            f"Avg latency: {report['logs']['average_ms']} ms | "
            f"P95: {report['logs']['p95_ms']} ms".replace("None", "N/A"),
        ),
        (
            False,
            f"Alerts: {report['alerts']['in_period']} triggered, "
            f"{report['alerts']['resolved_in_period']} resolved, "
            f"{report['alerts']['open_now']} open now",
        ),
        (
            False,
            f"ML Anomalies: {report['anomalies']['in_period']} detected "
            f"({report['anomalies']['high_severity']} HIGH)",
        ),
        (
            False,
            f"Incidents: {report['incidents']['in_period']} opened, "
            f"{report['incidents']['resolved_in_period']} resolved, "
            f"{report['incidents']['open_now']} open now, "
            f"{report['incidents']['verified_solutions']} solutions verified in period",
        ),
        (False, ""),
        (True, "Applications"),
    ]
    if not report["applications"]:
        lines.append((False, "No applications in selected scope."))
    else:
        for app in report["applications"]:
            lines.append(
                (
                    False,
                    f"- {app['name']} ({app['environment']}) | {app['status']} | "
                    f"logs={app['logs']} errors={app['errors']}",
                )
            )
    lines.append((False, ""))
    lines.append((True, "Top Errors"))
    if not report["top_errors"]:
        lines.append((False, "No errors recorded in this period."))
    else:
        for err in report["top_errors"]:
            lines.append((False, f"- ({err['count']}x) {err['message'][:90]}"))

    # Preserve unsupported glyphs as explicit Unicode escapes in the built-in fonts.
    if any(not line.isascii() for _, line in lines):
        lines.insert(
            2,
            (False, "Unsupported glyphs use Unicode escapes. JSON and CSV preserve original text."),
        )
    lines = [
        (bold, part)
        for bold, raw in lines
        for part in (
            textwrap.wrap(
                raw.encode("cp1252", "backslashreplace").decode("cp1252"), width=42 if bold else 50
            )
            or [""]
        )
    ]
    # Paginate cleanly at 46 lines per US Letter page.
    pages_lines = [lines[i : i + 46] for i in range(0, len(lines), 46)] or [[]]

    objects: list[bytes] = []

    def add_obj(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    catalog_id = add_obj(b"")
    pages_id = add_obj(b"")
    font_reg_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /Encoding /WinAnsiEncoding /BaseFont /Helvetica >>"
    )
    font_bold_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /Encoding /WinAnsiEncoding /BaseFont /Helvetica-Bold >>"
    )

    page_ids: list[int] = []
    for page_items in pages_lines:
        cmds = [b"BT", b"50 742 Td"]
        for bold, raw in page_items:
            font = b"/F2 12 Tf" if bold else b"/F1 10 Tf"
            cmds.append(font)
            cmds.append(b"(" + _pdf_escape(raw) + b") Tj")
            cmds.append(b"0 -15 Td")
        cmds.append(b"ET")
        stream = b"\n".join(cmds)
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode(
        "ascii"
    )
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)
