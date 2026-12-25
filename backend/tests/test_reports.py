import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from test_ingestion import BROWSER, EVENT, PATH, client, migrated, provision  # noqa: F401

from app.core.security import utc_now
from app.main import app, lifespan
from app.models.auth import Role, User
from app.services.reports import next_period_start, safe_csv

pytestmark = pytest.mark.usefixtures("migrated")
URL = "/api/v1/reports"


def log_event(i: int, message: str, **extra):
    return {
        **EVENT,
        "event_id": f"rep-{i}",
        "timestamp": utc_now().replace(tzinfo=UTC).isoformat(),
        "message": message,
        **extra,
    }


def test_schedule_period_boundaries_and_csv_escaping():
    sample = datetime(2026, 12, 25, 19, 0, 0)  # 2026-12-26 00:30 IST (Saturday)
    assert next_period_start(sample, "daily") == datetime(2026, 12, 26, 18, 30, 0)
    assert next_period_start(sample, "weekly") == datetime(2026, 12, 27, 18, 30, 0)
    assert next_period_start(sample, "monthly") == datetime(2026, 12, 31, 18, 30, 0)
    assert safe_csv("=cmd|'/c calc'!A0") == "'=cmd|'/c calc'!A0"
    assert safe_csv("normal text") == "normal text"


def test_reports_preview_exports_schedules_and_isolation():
    async def run():
        async with lifespan(app), client() as http, client() as other:
            alice_app, alice_headers = await provision(http, "alice")
            bob_app, bob_headers = await provision(other, "bob")

            await http.post(
                PATH,
                headers=alice_headers,
                json=log_event(1, "=SUM(1,2) Checkout failure", response_time_ms=120),
            )
            await other.post(
                PATH,
                headers=bob_headers,
                json=log_event(2, "Bob secret event"),
            )
            await app.state.log_worker.queue.join()

            inc = (
                await http.post(
                    "/api/v1/incidents",
                    headers=BROWSER,
                    json={"application_id": alice_app, "title": "Checkout incident"},
                )
            ).json()
            await http.patch(
                f"/api/v1/incidents/{inc['id']}/transition",
                headers=BROWSER,
                json={"action": "resolve", "resolution": "Rolled back release"},
            )
            await http.post(f"/api/v1/incidents/{inc['id']}/verify", headers=BROWSER, json={})

            # Date validation.
            assert (
                await http.get(f"{URL}/preview?start=2026-12-10&end=2026-12-01")
            ).status_code == 422
            assert (
                await http.get(f"{URL}/preview?start=2025-01-01&end=2026-12-31")
            ).status_code == 422
            assert (await http.get(f"{URL}/preview?start=2026-12-01")).status_code == 422

            # Tenant isolation on preview & export.
            assert (await http.get(f"{URL}/preview?application_id={bob_app}")).status_code == 404
            assert (
                await http.get(f"{URL}/export?format=pdf&application_id={bob_app}")
            ).status_code == 404

            # Preview counts match Alice's scoped data only.
            preview = (
                await http.get(f"{URL}/preview?application_id={alice_app}&period=weekly")
            ).json()
            assert preview["logs"]["total"] == 1
            assert preview["logs"]["errors"] == 1
            assert preview["logs"]["p95_ms"] == 120
            assert preview["incidents"]["verified_solutions"] == 1

            # JSON export.
            jres = await http.get(f"{URL}/export?format=json&application_id={alice_app}")
            assert jres.status_code == 200
            assert jres.headers["x-content-type-options"] == "nosniff"
            assert jres.json()["logs"]["total"] == 1
            assert "Bob" not in jres.text

            # CSV export escapes formula-leading message.
            cres = await http.get(f"{URL}/export?format=csv&application_id={alice_app}")
            assert cres.status_code == 200
            assert "text/csv" in cres.headers["content-type"]
            assert "'=SUM(1,2)" in cres.text

            # PDF export emits valid PDF 1.4 document.
            pres = await http.get(f"{URL}/export?format=pdf&application_id={alice_app}")
            assert pres.status_code == 200
            assert pres.headers["content-type"] == "application/pdf"
            assert pres.content.startswith(b"%PDF-1.4\n")
            assert b"%%EOF" in pres.content
            assert b"xref" in pres.content

            # Schedules CRUD, duplicate, isolation, run, and viewer check.
            assert (
                await http.post(
                    f"{URL}/schedules",
                    json={"name": "No CSRF", "period": "weekly", "format": "pdf"},
                )
            ).status_code == 403
            assert (
                await http.post(
                    f"{URL}/schedules",
                    headers=BROWSER,
                    json={
                        "name": "Foreign",
                        "application_id": bob_app,
                        "period": "weekly",
                        "format": "pdf",
                    },
                )
            ).status_code == 404
            created = await http.post(
                f"{URL}/schedules",
                headers=BROWSER,
                json={
                    "name": "Weekly PDF",
                    "application_id": alice_app,
                    "period": "weekly",
                    "format": "pdf",
                },
            )
            assert created.status_code == 201, created.text
            sched_id = created.json()["id"]
            assert (
                await http.post(
                    f"{URL}/schedules",
                    headers=BROWSER,
                    json={
                        "name": "Weekly PDF",
                        "application_id": alice_app,
                        "period": "weekly",
                        "format": "pdf",
                    },
                )
            ).status_code == 409
            assert (
                await other.delete(f"{URL}/schedules/{sched_id}", headers=BROWSER)
            ).status_code == 404

            ran = await http.post(f"{URL}/schedules/{sched_id}/run", headers=BROWSER, json={})
            assert ran.status_code == 200
            assert ran.json()["schedule"]["last_run_at"].endswith("Z")
            assert ran.json()["report"]["logs"]["total"] == 1

            toggled = await http.patch(
                f"{URL}/schedules/{sched_id}",
                headers=BROWSER,
                json={
                    "name": "Weekly PDF",
                    "application_id": alice_app,
                    "period": "monthly",
                    "format": "csv",
                    "enabled": False,
                },
            )
            assert toggled.status_code == 200
            assert toggled.json()["enabled"] is False
            assert toggled.json()["format"] == "csv"

            async with AsyncSession(app.state.engine) as db:
                alice = await db.get(User, 1)
                alice.role = Role.viewer
                await db.commit()
            assert (
                await http.post(f"{URL}/schedules/{sched_id}/run", headers=BROWSER, json={})
            ).status_code == 403
            assert (await http.get(f"{URL}/schedules")).status_code == 200

            async with AsyncSession(app.state.engine) as db:
                alice = await db.get(User, 1)
                alice.role = Role.developer
                await db.commit()
            assert (
                await http.delete(f"{URL}/schedules/{sched_id}", headers=BROWSER)
            ).status_code == 204
            assert not (await http.get(f"{URL}/schedules")).json()

    asyncio.run(run())
