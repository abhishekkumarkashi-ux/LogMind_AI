import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from test_ingestion import BROWSER, PATH, client, migrated, provision  # noqa: F401

from app.main import app, lifespan
from app.ml.features import NAMES, Bucket, minute
from app.ml.score import decide, score
from app.ml.train import metrics
from app.models.ml import ModelVersion
from scripts.synthetic import generate


def test_values_and_missing():
    b = Bucket()
    for i in range(20):
        b.add(
            SimpleNamespace(
                level="ERROR" if i % 2 else "INFO",
                response_time_ms=i,
                fingerprint="same",
                cpu_percent=None,
                memory_percent=42,
                request_rate=None,
                db_latency_ms=None,
                dataset=None,
                truth=None,
            )
        )
    assert b.finish(datetime(2025, 1, 1))["values"] == [
        20,
        10,
        50,
        0,
        0,
        9.5,
        18,
        None,
        42,
        None,
        None,
        1,
    ]
    assert metrics([{"label": None}], [True]) == {"flagged": 1}
    with pytest.raises(ValueError):
        score({"format": 0}, [])


async def send(http, headers, events):
    for i in range(0, len(events), 100):
        response = await http.post(PATH + "/bulk", headers=headers, json=events[i : i + 100])
        assert response.status_code == 200, response.text
        await app.state.log_worker.queue.join()


@pytest.mark.usefixtures("migrated")
def test_real_training_restart_scoring_and_alert():
    async def run():
        start = minute(datetime.now(UTC)) - timedelta(minutes=180)
        async with client() as http, client() as other:
            async with lifespan(app):
                ident, headers = await provision(http, "alice")
                await provision(other, "bob")
                query = "?application_id=" + str(ident)
                status = "/api/v1/ml/status" + query
                train = "/api/v1/ml/train" + query
                findings = "/api/v1/anomalies" + query
                history = "/api/v1/ml/evaluation" + query
                assert (await http.get(status)).json()["state"] == "insufficient_data"
                assert (await http.post(train, headers=BROWSER, json={})).status_code == 422
                for url in (status, history, findings):
                    assert (await other.get(url)).status_code == 404
                assert (await other.post(train, headers=BROWSER, json={})).status_code == 404
                await send(http, headers, list(generate(start, 150)))
                assert (await http.get(status)).json()["state"] == "untrained"
                response = await http.post(train, headers=BROWSER, json={})
                assert response.status_code == 200, response.text
                version = response.json()
                ev = version["evaluation"]
                print("Synthetic holdout", ev)
                assert ev["training"] == 120 and ev["holdout"] == 30
                assert ev["hybrid"]["detected_episodes"] == 6
                assert ev["last_training"] < ev["first_test"]
                assert ev["max_export_error"] < 1e-10 and ev["forest"]["positives"] == 12
                assert len(ev["features_used"]) == len(NAMES)
                assert not (await http.get(findings)).json()
                assert "artifact" not in version
            async with lifespan(app):
                assert (await http.get(status)).json()["state"] == "trained"
                assert len((await http.get(history)).json()) == 1
                await send(
                    http,
                    headers,
                    list(generate(start + timedelta(minutes=151), 4, forced="error_spike")),
                )
                await app.state.detector.scan()
                await app.state.detector.scan()
                results = (await http.get(findings)).json()
                assert 0 < len(results) <= 4
                assert all(a["anomaly_score"] > ev["threshold"] for a in results)
                assert results[0]["evidence_json"]["deviations"]
                assert results[0]["anomaly_type"] == "range_deviation"
                assert results[0]["evidence_json"]["trigger"] == "range_deviation"
                assert (await http.get(status)).json()["model"]["scored"] == 4
                rule = dict(
                    application_id=ident,
                    rule_name="ML findings",
                    metric="anomaly_count",
                    threshold=0,
                )
                created = await http.post("/api/v1/alerts/rules", headers=BROWSER, json=rule)
                assert created.status_code == 201
                assert len((await http.get("/api/v1/alerts")).json()) == 1
                async with AsyncSession(app.state.engine) as db:
                    model = await db.get(ModelVersion, version["id"])
                    model.artifact = {"format": 0}
                    await db.commit()
                await send(http, headers, list(generate(start + timedelta(minutes=160), 1)))
                await app.state.detector.scan()
                assert (await http.get(status)).json()["state"] == "degraded"
                assert len((await http.get(findings)).json()) == len(results)

    asyncio.run(run())


@pytest.mark.parametrize(("seed", "rate"), [(17, 6), (91, 15), (203, 8), (514, 12)])
@pytest.mark.usefixtures("migrated")
def test_independent_holdouts(seed, rate):
    async def run():
        async with lifespan(app), client() as http:
            ident, headers = await provision(http, "holdout")
            start = minute(datetime.now(UTC)) - timedelta(minutes=180)
            await send(http, headers, list(generate(start, 150, seed=seed, rate=rate)))
            result = await http.post(
                f"/api/v1/ml/train?application_id={ident}", headers=BROWSER, json={}
            )
            ev = result.raise_for_status().json()["evaluation"]
            assert ev["hybrid"]["detected_episodes"] == 6
            assert ev["hybrid"]["recall"] == 1
            for method in ("forest", "baseline", "hybrid"):
                metrics = ev[method]
                assert metrics["episodes"] == 6 and metrics["positives"] == 12
                assert 0 <= metrics["false_positive_rate"] <= 1
                assert 0 <= metrics["detected_episodes"] <= metrics["episodes"]
                print("holdout", seed, method, metrics)

    asyncio.run(run())


def test_decision_policy_and_legacy_versions():
    names = ["average_ms", "p95_ms", "cpu_percent", "critical_count"]
    legacy = dict(names=names, means=[10, 10, 10, 0], scales=[1, 1, 1, 0], threshold=0.6)
    model = {**legacy, "bounds": {key: [5, 15] for key in names}}
    model["bounds"]["critical_count"] = [0, 0]
    # High forest score alone should not trigger a new hybrid model.
    assert decide(legacy, [10, 10, 10, 0], 0.8)[0] == "isolation_forest"
    assert decide(model, [10, 10, 10, 0], 0.8)[0] is None
    assert decide(model, [13, 13, None, 0], 0.8)[0] is None
    assert decide(model, [13, 13, 13, 0], 0.8)[0] == "corroborated_forest"
    assert decide(model, [13, 13, 13, 0], 0.2)[0] is None
    assert decide(model, [14, 10, 10, 0], 0.2)[0] is None
    assert decide(model, [18, 10, 10, 0], 0.2)[0] == "range_deviation"
    assert decide(model, [None, None, None, 1], 0.2)[0] == "range_deviation"
    assert decide(model, [None] * 4, 0.8)[0] is None
