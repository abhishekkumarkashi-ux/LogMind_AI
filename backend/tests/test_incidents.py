import asyncio
from datetime import UTC

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from test_ingestion import BROWSER, EVENT, PATH, client, migrated, provision  # noqa: F401
from test_live import issue, socket

from app.core.security import utc_now
from app.main import app, lifespan
from app.models.auth import Role, User

pytestmark = pytest.mark.usefixtures("migrated")
URL = "/api/v1/incidents"


def log_event(i: int, **extra):
    return {
        **EVENT,
        "event_id": f"inc-{i}",
        "timestamp": utc_now().replace(tzinfo=UTC).isoformat(),
        **extra,
    }


def test_incident_lifecycle_evidence_ws_and_verification():
    async def run():
        async with lifespan(app), client() as http, client() as other:
            alice_app, alice_headers = await provision(http, "alice")
            bob_app, bob_headers = await provision(other, "bob")

            # Seed one log and one alert for Alice, one log for Bob.
            log_res = await http.post(PATH, headers=alice_headers, json=log_event(1))
            assert log_res.status_code == 200
            alice_log_id = log_res.json()["ids"][0]
            bob_log_res = await other.post(PATH, headers=bob_headers, json=log_event(2))
            bob_log_id = bob_log_res.json()["ids"][0]
            rule_res = await http.post(
                "/api/v1/alerts/rules",
                headers=BROWSER,
                json=dict(
                    application_id=alice_app,
                    rule_name="Errors",
                    metric="error_count",
                    threshold=0,
                    time_window_seconds=300,
                    cooldown_seconds=60,
                ),
            )
            assert rule_res.status_code == 201
            alice_alert_id = (await http.get("/api/v1/alerts")).json()[0]["id"]

            # Cross-app / cross-owner evidence must be rejected with 404.
            bad_create = await http.post(
                URL,
                headers=BROWSER,
                json=dict(
                    application_id=alice_app,
                    title="Bad evidence",
                    evidence=[{"kind": "log", "ref_id": bob_log_id}],
                ),
            )
            assert bad_create.status_code == 404

            # Missing CSRF header rejected.
            assert (
                await http.post(URL, json=dict(application_id=alice_app, title="No CSRF"))
            ).status_code == 403

            async with socket("incidents") as (send, read):
                await read()
                await send((await issue(http, alice_app, "incidents")).json())
                assert (await read())["through_id"] == 0
                await send({"type": "resume", "after_id": 0})

                created = await http.post(
                    URL,
                    headers=BROWSER,
                    json=dict(
                        application_id=alice_app,
                        title="Checkout failure password=supersecret",
                        summary="Elevated 500s on checkout",
                        severity="CRITICAL",
                        evidence=[
                            {"kind": "log", "ref_id": alice_log_id, "note": "Initial trace"},
                        ],
                    ),
                )
                assert created.status_code == 201, created.text
                detail = created.json()
                inc_id = detail["id"]
                assert "supersecret" not in detail["title"]
                assert "[REDACTED]" in detail["title"]
                assert len(detail["evidence"]) == 1

                frame = await read()
                assert frame["type"] == "incidents"
                assert frame["items"][0]["kind"] == "CREATED"
                await send({"type": "ack", "through_id": frame["through_id"]})

            # Owner isolation.
            assert (await other.get(f"{URL}/{inc_id}")).status_code == 404
            assert (
                await other.patch(
                    f"{URL}/{inc_id}/transition",
                    headers=BROWSER,
                    json={"action": "investigate"},
                )
            ).status_code == 404

            # Attach alert evidence; duplicate rejected with 409.
            att = await http.post(
                f"{URL}/{inc_id}/evidence",
                headers=BROWSER,
                json={"kind": "alert", "ref_id": alice_alert_id, "note": "Triggered rule"},
            )
            assert att.status_code == 201
            dup = await http.post(
                f"{URL}/{inc_id}/evidence",
                headers=BROWSER,
                json={"kind": "alert", "ref_id": alice_alert_id},
            )
            assert dup.status_code == 409

            # Verify before resolving fails with 409.
            assert (
                await http.post(f"{URL}/{inc_id}/verify", headers=BROWSER, json={})
            ).status_code == 409
            # Resolve without resolution summary fails with 422.
            assert (
                await http.patch(
                    f"{URL}/{inc_id}/transition",
                    headers=BROWSER,
                    json={"action": "resolve"},
                )
            ).status_code == 422

            # Valid lifecycle: OPEN -> INVESTIGATING -> MITIGATED -> RESOLVED -> VERIFY
            assert (
                await http.patch(
                    f"{URL}/{inc_id}/transition",
                    headers=BROWSER,
                    json={"action": "investigate"},
                )
            ).status_code == 200
            assert (
                await http.patch(
                    f"{URL}/{inc_id}/transition",
                    headers=BROWSER,
                    json={"action": "mitigate", "note": "Traffic shifted"},
                )
            ).status_code == 200
            resolved = await http.patch(
                f"{URL}/{inc_id}/transition",
                headers=BROWSER,
                json={
                    "action": "resolve",
                    "root_cause": "Pool exhausted",
                    "resolution": "Increased connection pool and restarted worker",
                },
            )
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "RESOLVED"
            assert resolved.json()["solution_verified"] is False

            # Illegal transition from RESOLVED.
            assert (
                await http.patch(
                    f"{URL}/{inc_id}/transition",
                    headers=BROWSER,
                    json={"action": "mitigate"},
                )
            ).status_code == 409

            verified = await http.post(f"{URL}/{inc_id}/verify", headers=BROWSER, json={})
            assert verified.status_code == 200
            body = verified.json()
            assert body["solution_verified"] is True
            assert body["verified_by_name"] == "alice"
            assert body["verified_at"].endswith("Z")

            counts = (await http.get(f"{URL}/summary?application_id={alice_app}")).json()
            assert counts["active"] == 0
            assert counts["resolved"] == 1
            assert counts["verified"] == 1

            # Editing resolution resets verification so humans must re-verify.
            edited = await http.patch(
                f"{URL}/{inc_id}",
                headers=BROWSER,
                json={"resolution": "Updated fix description"},
            )
            assert edited.status_code == 200
            assert edited.json()["solution_verified"] is False

            # Re-verify then reopen clears verified flag and resolved_at.
            assert (
                await http.post(f"{URL}/{inc_id}/verify", headers=BROWSER, json={})
            ).status_code == 200
            reopened = await http.patch(
                f"{URL}/{inc_id}/transition",
                headers=BROWSER,
                json={"action": "reopen"},
            )
            assert reopened.status_code == 200
            assert reopened.json()["status"] == "OPEN"
            assert reopened.json()["solution_verified"] is False
            assert reopened.json()["resolved_at"] is None

            # Viewer cannot mutate incidents or evidence.
            ev_id = att.json()["id"]
            assert (
                await http.delete(f"{URL}/{inc_id}/evidence/{ev_id}", headers=BROWSER)
            ).status_code == 204
            async with AsyncSession(app.state.engine) as db:
                alice = await db.get(User, 1)
                alice.role = Role.viewer
                await db.commit()
            assert (
                await http.post(
                    URL, headers=BROWSER, json=dict(application_id=alice_app, title="Blocked")
                )
            ).status_code == 403
            assert (await http.get(f"{URL}/{inc_id}")).status_code == 200

            # Cascade delete cleans up incidents and events.
            async with AsyncSession(app.state.engine) as db:
                alice = await db.get(User, 1)
                alice.role = Role.developer
                await db.commit()
            assert (
                await http.delete(f"/api/v1/applications/{alice_app}", headers=BROWSER)
            ).status_code == 204
            assert not (await http.get(f"{URL}?status=ALL")).json()
            assert not (await http.get(f"{URL}/events")).json()
            assert bob_app > 0

    asyncio.run(run())
