import asyncio
import logging
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utc_now
from app.models.alerts import Alert, AlertEvent, AlertRule
from app.models.applications import Application
from app.models.logs import Log
from app.models.ml import Anomaly
from app.services.analytics import ERROR

logger = logging.getLogger(__name__)


async def measurement(db, rule, now):
    if rule.metric == "heartbeat_age":
        last = await db.scalar(
            select(Application.last_seen_at).where(Application.id == rule.application_id)
        )
        return max(0, (now - (last or rule.created_at)).total_seconds())
    start = now - timedelta(seconds=rule.time_window_seconds)
    if rule.metric == "anomaly_count":
        return await db.scalar(
            select(func.count())
            .select_from(Anomaly)
            .where(
                Anomaly.application_id == rule.application_id,
                Anomaly.detected_at > start,
                Anomaly.detected_at <= now,
            )
        )
    scope = [Log.application_id == rule.application_id, Log.timestamp <= now]
    if rule.metric in ("cpu_percent", "memory_percent"):
        # Require observed coverage, including the sample at or immediately before the start.
        path = "$." + rule.metric
        value = func.json_extract(Log.metadata_json, path)
        gap = timedelta(seconds=90)
        query = (
            select(Log.timestamp, value)
            .where(
                *scope,
                Log.timestamp >= start - gap,
                func.json_type(Log.metadata_json, path).in_(("real", "integer")),
                value.between(0, 100),
            )
            .order_by(Log.timestamp.desc(), Log.id.desc())
            .execution_options(yield_per=128)
        )
        rows = await db.stream(query)
        previous = now
        minimum = 100
        try:
            async for at, reading in rows:
                if previous - at > gap:
                    return None
                minimum = min(reading, minimum)
                if not rule.time_window_seconds or at <= start:
                    return minimum
                if not exceeds(rule, reading):
                    return reading
                previous = at
        finally:
            await rows.close()
        return None
    metric = {
        "error_count": func.count().filter(ERROR),
        "critical_count": func.count().filter(Log.level == "CRITICAL"),
        "error_rate": 100.0 * func.count().filter(ERROR) / func.nullif(func.count(), 0),
        "average_ms": func.avg(Log.response_time_ms),
    }[rule.metric]
    return await db.scalar(select(metric).where(*scope, Log.timestamp > start))


def describe(rule, value, recovered=False):
    label, unit = {
        "anomaly_count": ("Anomaly count", ""),
        "error_count": ("Error count", ""),
        "critical_count": ("Critical count", ""),
        "error_rate": ("Error rate", "%"),
        "average_ms": ("Mean latency", " ms"),
        "cpu_percent": ("CPU", "%"),
        "memory_percent": ("Memory", "%"),
        "heartbeat_age": ("Heartbeat age", " s"),
    }[rule.metric]
    reading = f"{value:.3f}".rstrip("0").rstrip(".") + unit
    if recovered:
        return f"{rule.rule_name} · {label} returned to {reading}"
    return f"{rule.rule_name} · {label} {reading} {rule.operator} {rule.threshold:g}{unit}"


def exceeds(rule, value):
    return value > rule.threshold if rule.operator == ">" else value >= rule.threshold


def record(db, alert, kind, now, message):
    db.add(
        AlertEvent(
            application_id=alert.application_id,
            alert_id=alert.id,
            kind=kind,
            severity=alert.severity,
            created_at=now,
            message=message,
        )
    )


def resolve(db, alert, now, kind):
    alert.status = "RESOLVED"
    alert.resolved_at = now
    record(db, alert, kind, now, alert.message)


async def active(db, rule):
    return await db.scalar(
        select(Alert).where(Alert.rule_id == rule.id, Alert.status != "RESOLVED")
    )


async def evaluate(db, rule, now):
    if not rule.enabled:
        return False
    value = await measurement(db, rule, now)
    if value is None:
        return False
    if not exceeds(rule, value):
        if not rule.in_breach:
            return False
        rule.in_breach = False
        latest = await db.scalar(
            select(Alert).where(Alert.rule_id == rule.id).order_by(Alert.id.desc()).limit(1)
        )
        if latest is not None:
            if latest.status != "RESOLVED":
                latest.status = "RESOLVED"
                latest.resolved_at = now
            record(
                db,
                latest,
                "RECOVERED",
                now,
                describe(rule, value, recovered=True),
            )
        return True
    if rule.in_breach or (
        rule.last_triggered_at
        and now < rule.last_triggered_at + timedelta(seconds=rule.cooldown_seconds)
    ):
        return False
    alert = Alert(
        application_id=rule.application_id,
        rule_id=rule.id,
        severity=rule.severity,
        message=describe(rule, value),
        status="OPEN",
        triggered_at=now,
    )
    rule.in_breach = True
    rule.last_triggered_at = now
    db.add(alert)
    await db.flush()
    record(db, alert, "OPEN", now, alert.message)
    return True


def notify(hub, app_id):
    # A failed socket wake-up must never roll back a persisted notification.
    try:
        hub.alerts(app_id)
    except Exception:
        logger.exception("Alert wake-up failed. History remains available.")


class AlertMonitor:
    def __init__(self, engine, hub):
        self.engine = engine
        self.hub = hub
        self.lock = asyncio.Lock()
        self.stop = asyncio.Event()
        self.degraded = False
        self.task = None

    async def enabled_ids(self):
        cursor = 0
        while not self.stop.is_set():
            async with AsyncSession(self.engine) as db:
                ids = (
                    await db.scalars(
                        select(AlertRule.id)
                        .where(AlertRule.enabled, AlertRule.id > cursor)
                        .order_by(AlertRule.id)
                        .limit(64)
                    )
                ).all()
            for ident in ids:
                yield ident
            if len(ids) < 64:
                break
            cursor = ids[-1]

    async def scan(self):
        failed = False
        async for ident in self.enabled_ids():
            if self.stop.is_set():
                break
            try:
                async with AsyncSession(self.engine) as db:
                    # Acquire pool slots before the shared transition lock, like API requests.
                    await db.connection()
                    async with self.lock:
                        rule = await db.get(AlertRule, ident)
                        if rule and await evaluate(db, rule, utc_now()):
                            app_id = rule.application_id
                            await db.commit()
                            notify(self.hub, app_id)
            except Exception:
                failed = True
                logger.exception("Could not evaluate alert rule %s", ident)
        self.degraded = failed

    async def run(self):
        while not self.stop.is_set():
            try:
                await self.scan()
            except Exception:
                self.degraded = True
                logger.exception("Could not scan alert rules")
            try:
                await asyncio.wait_for(self.stop.wait(), 3)
            except TimeoutError:
                pass

    async def close(self):
        self.stop.set()
        if self.task:
            await self.task
