"""Isolated release journey including real SDK loopback delivery and a restored database."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
import uvicorn
from test_ingestion import BROWSER, PATH, client, migrated, provision  # noqa: F401
from test_live import issue, socket
from test_ml import send

from app.core.config import ROOT, Settings
from app.main import app, lifespan
from app.ml.features import minute
from scripts.copy_database import copy_database
from scripts.synthetic import generate

API = "/api/v1/"


async def sdk_delivery(key, event):
    from logmind_sdk import LogMind

    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", ws="none", log_level="error")
    )
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(10):
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("SDK listener failed")
                await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        sdk = LogMind(key, base_url=f"http://127.0.0.1:{port}", service="worker")
        event["timestamp"] = datetime.fromisoformat(event["timestamp"])
        event["message"] = "quartzjournal checkout timeout"
        assert sdk.log(**event) == event["event_id"]
        assert await asyncio.to_thread(sdk.close)
    finally:
        server.should_exit = True
        await task


@pytest.mark.usefixtures("migrated")
def test_recovered_journey(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT.parent / "sdk" / "python"))

    async def run():
        async with client() as owner, client() as other:
            start = minute(datetime.now(UTC)) - timedelta(minutes=180)
            events = list(generate(start, 150))
            probe = events.pop(0)
            async with lifespan(app):
                ident, headers = await provision(owner, "alice")
                await provision(other, "bob")
                await sdk_delivery(headers["X-API-Key"], probe)
                await app.state.log_worker.queue.join()
                stored = (
                    (await owner.get(PATH, params={"application_id": ident}))
                    .raise_for_status()
                    .json()
                )
                assert stored[0]["event_id"] == probe["event_id"]
                backup = tmp_path / "archive.sqlite3"
                copy_database(Settings().database, backup)
                with pytest.raises(FileExistsError):
                    copy_database(Settings().database, backup)

            restored = tmp_path / "recovered"
            copy_database(backup, restored / "logmind.sqlite3")
            monkeypatch.setenv("LOGMIND_DATA_DIR", str(restored))
            async with lifespan(app):
                assert (await owner.get("/health/ready")).status_code == 200
                query = f"?application_id={ident}"
                async with socket() as (write, read):
                    await read()
                    await write((await issue(owner, ident)).json())
                    assert (await read())["through_id"] == stored[0]["id"]
                    await write({"type": "resume", "after_id": stored[0]["id"]})
                    await send(owner, headers, events[:1])
                    assert (await read())["items"][0]["event_id"] == events[0]["event_id"]
                search = PATH + "/search?q=quartzjournal"
                assert (await owner.get(search)).json()["items"][0]["id"] == stored[0]["id"]
                assert not (await other.get(search)).json()["items"]
                await send(owner, headers, events[1:])
                overview = API + "analytics/overview" + query
                assert (await owner.get(overview)).json()["total"] == len(events) + 1
                trained = await owner.post(API + "ml/train" + query, headers=BROWSER, json={})
                assert trained.status_code == 200, trained.text
                await send(
                    owner,
                    headers,
                    list(generate(start + timedelta(minutes=151), 4, forced="error_spike")),
                )
                await app.state.detector.scan()
                anomaly = (await owner.get(API + "anomalies" + query)).json()[0]
                rule = dict(
                    application_id=ident, rule_name="Findings", metric="anomaly_count", threshold=0
                )
                (
                    await owner.post(API + "alerts/rules", headers=BROWSER, json=rule)
                ).raise_for_status()
                alert = (await owner.get(API + "alerts")).json()[0]
                incident = dict(
                    application_id=ident,
                    title="Quartzjournal checkout rollback",
                    evidence=[
                        dict(kind="log", ref_id=stored[0]["id"]),
                        dict(kind="anomaly", ref_id=anomaly["id"]),
                        dict(kind="alert", ref_id=alert["id"]),
                    ],
                )
                created = await owner.post(API + "incidents", headers=BROWSER, json=incident)
                detail = created.raise_for_status().json()
                assert len(detail["evidence"]) == 3
                route = API + "incidents/" + str(detail["id"])
                (
                    await owner.patch(
                        route + "/transition",
                        headers=BROWSER,
                        json=dict(action="resolve", resolution="Quartzjournal rollback complete"),
                    )
                ).raise_for_status()
                (await owner.post(route + "/verify", headers=BROWSER, json={})).raise_for_status()
                assert (await other.get(route)).status_code == 404
                for question, expected in [
                    ("quartzjournal rollback", "incident"),
                    ("checkout rollback", "incident"),
                    ("xylophone harmonica", None),
                    ("photosynthesis chlorophyll", None),
                ]:
                    res = await owner.post(
                        API + "assistant/query",
                        headers=BROWSER,
                        json=dict(application_id=ident, question=question, consent=True),
                    )
                    citations = res.raise_for_status().json()["citations"]
                    if expected:
                        assert citations[0]["kind"] == expected and citations[0]["verified"]
                        assert citations[0]["ref_id"] == detail["id"]
                    else:
                        assert not citations
                export = API + "reports/export" + query
                assert (await other.get(export)).status_code == 404
                report = (await owner.get(export)).json()
                assert report["incidents"]["verified_solutions"] == 1
                assert (await owner.get(export + "&format=pdf")).content.startswith(b"%PDF")

    asyncio.run(run())


@pytest.mark.usefixtures("migrated")
def test_concurrent_delivery_and_reads(monkeypatch):
    monkeypatch.setenv("LOGMIND_BUSY_TIMEOUT_MS", "3000")

    async def run():
        async with lifespan(app), client() as owner, client() as other:
            _, headers = await provision(owner, "alice")
            await provision(other, "bob")
            events = list(generate(datetime.now(UTC) - timedelta(minutes=5), 3))[:20]
            responses = await asyncio.gather(
                *(owner.post(PATH + "/bulk", headers=headers, json=events) for _ in range(4)),
                owner.get(API + "analytics/overview"),
                other.get(API + "reports/preview"),
            )
            for response in responses:
                response.raise_for_status()
            assert sum(x.json()["inserted"] for x in responses[:4]) == len(events)
            assert responses[-1].json()["logs"]["total"] == 0
            await app.state.log_worker.queue.join()
            assert (await owner.get(API + "reports/preview")).json()["logs"]["total"] == len(events)

    asyncio.run(run())
