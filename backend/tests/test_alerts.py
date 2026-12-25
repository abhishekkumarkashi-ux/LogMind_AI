import asyncio
from datetime import UTC, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from test_ingestion import BROWSER, EVENT, PATH, client, migrated, provision  # noqa: F401
from test_live import issue, socket

from app.core.security import utc_now
from app.main import app, lifespan
from app.models.auth import Role, User
from app.services import alerts

pytestmark = pytest.mark.usefixtures("migrated")
URL = "/api/v1/alerts"
RULES = URL + "/rules"


def rule(app_id, metric="error_count", **options):
    return (
        dict(
            application_id=app_id,
            rule_name=metric,
            metric=metric,
            threshold=0,
            time_window_seconds=30,
            cooldown_seconds=120,
        )
        | options
    )


def event(i, at, **options):
    return {**EVENT, "timestamp": at.replace(tzinfo=UTC).isoformat(), "event_id": str(i), **options}


async def create(http, data):
    response = await http.post(RULES, headers=BROWSER, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_threshold_lifecycle_recovery_and_cooldown(monkeypatch):
    now = utc_now()
    monkeypatch.setattr(alerts, "utc_now", lambda: now)

    async def run():
        nonlocal now
        async with lifespan(app), client() as http, client() as other:
            application, headers = await provision(http, "alice")
            await provision(other, "bob")
            data = rule(application, threshold=1)
            assert (await other.post(RULES, headers=BROWSER, json=data)).status_code == 404
            await create(http, data)
            assert (await http.post(RULES, headers=BROWSER, json=data)).status_code == 409
            await http.post(PATH, headers=headers, json=event(1, now))
            await app.state.monitor.scan()
            assert not (await http.get(URL)).json()
            async with socket("alerts") as (send, read):
                await read()
                await send((await issue(http, application, "alerts")).json())
                assert (await read())["through_id"] == 0
                await send({"type": "resume", "after_id": 0})
                await http.post(PATH, headers=headers, json=event(2, now, level="CRITICAL"))
                await asyncio.gather(app.state.monitor.scan(), app.state.monitor.scan())
                frame = await read()
                assert frame["items"][0]["kind"] == "OPEN"
                await send({"type": "ack", "through_id": frame["through_id"]})
            (item,) = (await http.get(URL)).json()
            assert item["status"] == "OPEN"
            assert not (await other.get(URL + "/events")).json()
            path = URL + "/" + str(item["id"]) + "/"
            assert (
                await other.patch(path + "resolve", headers=BROWSER, json={})
            ).status_code == 404
            assert (
                await http.patch(path + "investigate", headers=BROWSER, json={})
            ).status_code == 409
            for action in ("acknowledge", "investigate", "resolve"):
                assert (
                    await http.patch(path + action, headers=BROWSER, json={})
                ).status_code == 200
            await app.state.monitor.scan()
            assert not (await http.get(URL)).json()
            now += timedelta(seconds=31)
            await app.state.monitor.scan()
            assert [r["kind"] for r in (await http.get(URL + "/events?after_id=0")).json()] == [
                "OPEN",
                "ACKNOWLEDGED",
                "INVESTIGATING",
                "RESOLVED",
                "RECOVERED",
            ]
            now += timedelta(seconds=75)
            await http.post(PATH + "/bulk", headers=headers, json=[event(i, now) for i in (3, 4)])
            await app.state.monitor.scan()
            assert not (await http.get(URL)).json()
            now += timedelta(seconds=14)
            await app.state.monitor.scan()
            assert len((await http.get(URL + "?history=true")).json()) == 2
            now += timedelta(seconds=16)
            await app.state.monitor.scan()
            assert (await http.get(URL + "/summary")).json()["latest"]["kind"] == "RECOVERED"
            assert not (await http.get(URL)).json()

    asyncio.run(run())


def test_metrics_heartbeat_and_notification_failure(monkeypatch):
    async def run():
        async with lifespan(app), client() as http:
            application, headers = await provision(http, "alice")
            now = utc_now()

            def failed(_):
                raise OSError("offline")

            monkeypatch.setattr(app.state.streams, "alerts", failed)
            for metric, n, seconds in [
                ("cpu_percent", 90, 120),
                ("memory_percent", 95, 0),
                ("average_ms", 100, 300),
                ("critical_count", 0, 300),
                ("error_rate", 49, 300),
                ("heartbeat_age", 60, 0),
            ]:
                await create(
                    http, rule(application, metric, threshold=n, time_window_seconds=seconds)
                )
            events = [
                event(
                    i,
                    now - timedelta(seconds=age),
                    level="CRITICAL" if i % 2 else "INFO",
                    metadata={"cpu_percent": 91, "memory_percent": 98},
                    response_time_ms=120,
                )
                for i, age in enumerate([121, 80, 40, 0])
            ]
            await http.post(PATH + "/bulk", headers=headers, json=events)
            await app.state.monitor.scan()
            assert (await http.get(URL + "/summary")).json()["active"] == 5
            monkeypatch.setattr(alerts, "utc_now", lambda: now + timedelta(seconds=70))
            await app.state.monitor.scan()
            assert (await http.get(URL + "/summary")).json()["active"] == 6
            await http.post("/api/v1/heartbeat", headers=headers, json={})
            monkeypatch.setattr(alerts, "utc_now", utc_now)
            await app.state.monitor.scan()
            assert (await http.get(URL + "/summary")).json()["active"] == 5
            assert (await http.get(URL + "/events")).json()[0]["kind"] == "RECOVERED"

    asyncio.run(run())


def test_restart_rule_edit_and_viewer():
    async def run():
        async with client() as http:
            async with lifespan(app):
                application, headers = await provision(http, "alice")
                await http.post(PATH, headers=headers, json=event(1, utc_now()))
                data = rule(application)
                result = await create(http, data)
            async with lifespan(app):
                await app.state.monitor.scan()
                assert len((await http.get(URL + "/events")).json()) == 1
                path = RULES + "/" + str(result["id"])
                assert (
                    await http.patch(path, headers=BROWSER, json=data | {"threshold": 2})
                ).status_code == 409
                assert (
                    await http.patch(path, headers=BROWSER, json=data | {"enabled": False})
                ).status_code == 200
                assert not (await http.get(URL)).json()
                assert (await http.get(URL + "/events")).json()[0]["kind"] == "DISABLED"
                async with AsyncSession(app.state.engine) as db:
                    user = await db.get(User, 1)
                    user.role = Role.viewer
                    await db.commit()
                assert (await http.patch(path, headers=BROWSER, json=data)).status_code == 403
                assert (await http.get(URL + "?history=true")).json()[0]["resolved_at"]

    asyncio.run(run())


def test_missing_samples_inclusive_threshold_and_cascade(monkeypatch):
    now = utc_now()
    monkeypatch.setattr(alerts, "utc_now", lambda: now)

    async def run():
        nonlocal now
        async with lifespan(app), client() as http:
            application, headers = await provision(http, "alice")
            config = rule(
                application, "memory_percent", threshold=95, operator=">=", time_window_seconds=0
            )
            assert (await http.post(RULES, json=config)).status_code == 403
            for invalid in [{"threshold": 101}, {"severity": "UNKNOWN"}, {"cooldown_seconds": -1}]:
                assert (
                    await http.post(RULES, headers=BROWSER, json=config | invalid)
                ).status_code == 422
            await create(http, config)
            await http.post(
                PATH, headers=headers, json=event(1, now, metadata={"memory_percent": 95})
            )
            await app.state.monitor.scan()
            assert "Memory 95% >= 95%" in (await http.get(URL)).json()[0]["message"]
            now += timedelta(seconds=91)
            await app.state.monitor.scan()
            assert len((await http.get(URL)).json()) == 1
            await http.post(
                PATH, headers=headers, json=event(2, now, metadata={"memory_percent": 63})
            )
            await app.state.monitor.scan()
            assert not (await http.get(URL)).json()
            assert (await http.get(URL + "/events")).json()[0]["kind"] == "RECOVERED"
            response = await http.delete(f"/api/v1/applications/{application}", headers=BROWSER)
            assert response.status_code == 204
            assert not (await http.get(URL + "/events")).json()

    asyncio.run(run())
