import asyncio
import csv
import io
import sqlite3

import pytest
from alembic import command
from alembic.config import Config
from test_ingestion import APPS, BROWSER, EVENT, PATH, client, provision

from app.core.config import ROOT, Settings
from app.main import app, lifespan
from app.services import explorer

SEARCH = PATH + "/search"
EXPORT = PATH + "/export"
SAVED = PATH + "/filters"
ROWS = [
    {
        **EVENT,
        "event_id": str(i),
        "service": "worker",
        "message": message,
        "status_code": status,
        "response_time_ms": ms,
        "trace_id": "trace-" + str(i % 2),
        "request_id": "req-" + str(i),
        "metadata": {"key": "test", "password": "hidden"},
        "stack_trace": "frame 1\nframe 2",
    }
    for i, (message, status, ms) in enumerate(
        [
            ("Cache miss", 404, 1),
            ("Payment timeout", 503, 250),
            ("Payment rejected", 400, 0),
            ("=Payment timeout, retry", 503, 450),
            ("Cache refreshed", None, None),
        ]
    )
]


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("LOGMIND_DATA_DIR", str(tmp_path))
    return Config(str(ROOT / "alembic.ini"))


@pytest.fixture
def migrated(config):
    command.upgrade(config, "head")


async def populate(http, email="alice"):
    ident, headers = await provision(http, email)
    assert (await http.post(PATH + "/bulk", headers=headers, json=ROWS)).json()["inserted"] == 5
    await app.state.log_worker.queue.join()
    return ident, headers


def test_fts_migration_backfill_and_triggers(config):
    async def seed():
        async with lifespan(app), client() as http:
            await populate(http)

    command.upgrade(config, "0004")
    asyncio.run(seed())
    command.upgrade(config, "head")
    db = sqlite3.connect(Settings().database)
    try:
        db.execute("pragma foreign_keys=on")
        if not db.execute("SELECT 1 FROM pragma_module_list WHERE name='fts5'").fetchone():
            pytest.skip("SQLite lacks FTS5")

        def count(term):
            return db.execute(
                "SELECT count(*) FROM log_messages WHERE log_messages MATCH ?", (term,)
            ).fetchone()[0]

        assert count("payment") == 3
        db.execute("UPDATE logs SET message='changed' WHERE event_id='1'")
        assert count("payment") == 2 and count("changed") == 1
        db.execute("DELETE FROM applications")
        assert count("changed") == 0 and count("payment") == 0
        db.execute("INSERT INTO log_messages(log_messages,rank) VALUES('integrity-check',1)")
    finally:
        db.close()


def test_filters_fallback_and_isolation(migrated, monkeypatch):
    async def run():
        async with lifespan(app), client() as one, client() as two:
            aid, _ = await populate(one)
            await populate(two, "bob")
            result = await one.get(
                SEARCH,
                params={
                    "q": "PAY time",
                    "service": "worker",
                    "level": "ERROR",
                    "environment": "development",
                    "application_id": aid,
                    "status_code": 503,
                    "min_ms": 200,
                    "max_ms": 300,
                    "trace_id": "trace-1",
                    "request_id": "req-1",
                    "start": "2024-02-01T06:30:00Z",
                    "end": "2024-02-01T06:30:00Z",
                },
            )
            assert result.status_code == 200, result.text
            rows = result.json()["items"]
            assert [r["event_id"] for r in rows] == ["1"]
            assert (await one.get(SEARCH, params={"fingerprint": rows[0]["fingerprint"]})).json()[
                "items"
            ] == rows
            assert (await one.get(SEARCH, params={"minutes": 5})).json()["items"] == []
            assert len((await one.get(SEARCH, params={"trace_id": "trace-1"})).json()["items"]) == 2
            assert (await one.get(SEARCH, params={"q": 'payment" OR 1=1 --'})).json()["items"] == []
            for query in [
                {"min_ms": 10, "max_ms": 1},
                {"q": "*"},
                {"cursor": "bad"},
                {"sort": "id;DELETE"},
                {"start": "2025-01-01"},
                {"minutes": 5, "end": "2024-01-01T00:00:00Z"},
            ]:
                assert (await one.get(SEARCH, params=query)).status_code == 422
            for path in (SEARCH, EXPORT):
                assert (await two.get(path, params={"application_id": aid})).status_code == 404
            assert all(r["application_id"] != aid for r in (await two.get(SEARCH)).json()["items"])

            async def absent(db):
                return False

            monkeypatch.setattr(explorer, "has_index", absent)
            fallback = (await one.get(SEARCH, params={"q": "Payment timeout"})).json()
            assert fallback["engine"] == "like" and len(fallback["items"]) == 2

    asyncio.run(run())


def test_cursor_ties_and_concurrent_arrival(migrated):
    async def run():
        async with lifespan(app), client() as http:
            _, headers = await populate(http)
            for sort in [
                "timestamp",
                "received_at",
                "status_code",
                "response_time_ms",
                "level",
                "service",
            ]:
                for order in ("asc", "desc"):
                    query = {"sort": sort, "order": order, "limit": 2}
                    expected = (await http.get(SEARCH, params={**query, "limit": 100})).json()[
                        "items"
                    ]
                    seen = []
                    for page in range(10):
                        result = (await http.get(SEARCH, params=query)).json()
                        seen += result["items"]
                        if not result["next_cursor"]:
                            break
                        query["cursor"] = result["next_cursor"]
                        if page == 0 and sort == "timestamp" and order == "asc":
                            await http.post(
                                PATH, headers=headers, json={**EVENT, "event_id": "late"}
                            )
                            assert (
                                await http.get(SEARCH, params={**query, "level": "INFO"})
                            ).status_code == 422
                    assert [r["id"] for r in seen] == [r["id"] for r in expected]
                    assert len({r["id"] for r in seen}) == len(expected)

    asyncio.run(run())


def test_export_and_saved_filters(migrated):
    async def run():
        async with lifespan(app), client() as one, client() as two:
            aid, _ = await populate(one)
            await populate(two, "bob")
            query = {"application_id": aid, "q": "payment", "status_code": 503}
            body = {"name": "Slow payments", "filters": query}
            assert (await one.post(SAVED, json=body)).status_code == 403
            assert (await two.post(SAVED, json=body, headers=BROWSER)).status_code == 404
            saved = await one.post(SAVED, json=body, headers=BROWSER)
            assert saved.status_code == 201, saved.text
            assert (await one.post(SAVED, json=body, headers=BROWSER)).status_code == 409
            assert (await one.get(SAVED)).json()[0]["filters"]["q"] == "payment"
            assert (await two.get(SAVED)).json() == []
            assert (await two.delete(SAVED + "/1", headers=BROWSER)).status_code == 404
            assert (await one.delete(SAVED + "/1", headers=BROWSER)).status_code == 204
            expected = (await one.get(SEARCH, params=query)).json()["items"]
            result = await one.get(EXPORT, params={**query, "format": "json"})
            assert (
                "hidden" not in result.text
                and "attachment" in result.headers["content-disposition"]
            )
            assert [r["id"] for r in result.json()] == [r["id"] for r in expected]
            assert result.json()[0]["metadata"]["password"] == "[REDACTED]"
            csv_result = await one.get(EXPORT, params={**query, "format": "csv"})
            rows = list(csv.DictReader(io.StringIO(csv_result.text)))
            assert len(rows) == 2 and rows[0]["message"].startswith("'=")
            assert rows[0]["stack_trace"] == "frame 1\nframe 2"
            assert (await one.get(EXPORT, params={"q": "absent", "format": "json"})).json() == []
            assert (await one.delete(APPS + "/1", headers=BROWSER)).status_code == 204

    asyncio.run(run())
