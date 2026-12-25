import asyncio

import pytest
from test_ingestion import APPS, BROWSER, EVENT, PATH, client, migrated, provision  # noqa: F401

from app.main import app, lifespan

pytestmark = pytest.mark.usefixtures("migrated")
BASE = "/api/v1/analytics/"
DAY = dict(start="2024-02-01", end="2024-02-01")


def test_scope_and_empty():
    async def run():
        async with lifespan(app), client() as http, client() as other:
            url = BASE + "overview"
            assert (await http.get(url)).status_code == 401
            ident, _ = await provision(http, "alice")
            await provision(other, "bob")
            for section in ["overview", "trends", "top-errors", "services", "latency"]:
                assert (
                    await other.get(BASE + section, params={"application_id": ident})
                ).status_code == 404
            for params in [
                {"start": "2024-01-01"},
                {"days": 367},
                {"days": 0},
                {**DAY, "end": "2024-01-31"},
                {**DAY, "end": "2025-03-01"},
            ]:
                assert (await http.get(url, params=params)).status_code == 422
            data = (await http.get(url)).json()
            assert len(data["applications"]) == 1
            assert data["total"] == data["active"] == 0
            assert data["error_rate"] is data["latency"]["p95_ms"] is None
            assert len(data["trends"]) == 7

    asyncio.run(run())


def test_ist_boundaries_health_and_latency():
    async def run():
        async with lifespan(app), client() as http:
            ident, headers = await provision(http, "alice")
            await http.post(APPS, headers=BROWSER, json={"name": "Quiet"})
            await http.post("/api/v1/heartbeat", headers=headers, json={"service": "worker"})
            events = [
                {
                    **EVENT,
                    "event_id": str(i),
                    "timestamp": stamp + "Z",
                    "level": level,
                    "response_time_ms": ms,
                    "service": "worker",
                }
                for i, (stamp, level, ms) in enumerate(
                    [
                        ("2024-01-31T18:29:59.999999", "ERROR", 800),
                        ("2024-01-31T18:30:00", "INFO", 0),
                        ("2024-02-01T00:30:00", "WARNING", None),
                        ("2024-02-01T12:00:00", "ERROR", 3),
                        ("2024-02-01T18:29:59.999999", "CRITICAL", 9),
                        ("2024-02-01T18:30:00", "ERROR", 500),
                    ]
                )
            ]
            assert (await http.post(PATH + "/bulk", headers=headers, json=events)).json()[
                "inserted"
            ] == 6
            await app.state.log_worker.queue.join()
            data = (await http.get(BASE + "overview", params=DAY)).json()
            assert data["total"] == 4 and data["previous_total"] == 1
            assert data["error_rate"] == 50 and data["errors"] == 2
            assert data["levels"]["WARNING"] == 1
            assert data["latency"] == dict(samples=3, average_ms=4, p95_ms=9)
            assert data["active"] == 1 and data["services"][0]["status"] == "connected"
            assert data["services"][0]["total"] == 4
            assert len(data["applications"]) == 2 and data["applications"][1]["total"] == 0
            assert sum(g["count"] for g in data["top_errors"]) == 2
            assert len(data["trends"]) == 24
            assert data["trends"][0]["average_ms"] == 0 and data["trends"][-1]["errors"] == 1
            for section in ["latency", "trends", "services", "top-errors"]:
                result = (
                    await http.get(BASE + section, params={**DAY, "application_id": ident})
                ).json()
                if section == "services":
                    assert len(result["applications"]) == 1
                    result = result["services"]
                assert result == data[section.replace("-", "_")]
            extra = [
                {**EVENT, "event_id": "test" + str(i), "response_time_ms": i} for i in range(1, 18)
            ]
            await http.post(PATH + "/bulk", headers=headers, json=extra)
            assert (await http.get(BASE + "latency", params=DAY)).json()["p95_ms"] == 16

    asyncio.run(run())
