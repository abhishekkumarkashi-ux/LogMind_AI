import asyncio
from collections import Counter
from datetime import datetime, timedelta
from random import Random

import pytest
from test_ingestion import EVENT, PATH, client, migrated, provision  # noqa: F401

from app.api.v1 import analytics
from app.main import app, lifespan
from app.services import ranking_queries
from app.services.ranking import Candidate, Sample, SlidingWindow, top_k

URL = "/api/v1/analytics/rankings"
NOW = datetime(2024, 2, 1, 10)


@pytest.mark.parametrize("k", [1, 5, 10, 17, 25, 100])
def test_against_sorted_reference(k):
    rng = Random(123)
    data = [rng.randrange(180) for _ in range(3000)]
    totals = Counter(data)
    groups = [Candidate((n, ""), count, count, 0) for n, count in totals.items()]
    rng.shuffle(groups)
    assert [g.key[0] for g in top_k(groups, k)] == sorted(totals, key=lambda n: (-totals[n], n))[:k]


def test_deque_expiry_and_means():
    width = timedelta(minutes=5)
    window = SlidingWindow(width)
    rows = []
    for i in range(32):
        at = NOW + timedelta(minutes=i)
        sample = Sample(at, (i % 4, ""), i * 1000, i)
        rows.append(sample)
        window.add(sample)
        end = at + timedelta(minutes=1)
        window.advance(end)
        active = [s for s in rows if end - width <= s.at < end]
        counts = Counter(s.key for s in active)
        assert {g.key: g.count for g in window.rank(25)} == counts
        expected = {
            key: sum(s.row_id for s in active if s.key == key) / n for key, n in counts.items()
        }
        assert {g.key: g.score for g in window.rank(25, True)} == expected
    window.advance(NOW + timedelta(hours=1))
    assert not window.events and not window.groups
    with pytest.raises(ValueError):
        window.add(rows[0])
    for k in (0, 101):
        with pytest.raises(ValueError):
            top_k([], k)


@pytest.mark.usefixtures("migrated")
def test_rolling_and_sql_equivalence(monkeypatch):
    monkeypatch.setattr(analytics, "utc_now", lambda: NOW)

    async def run():
        async with lifespan(app), client() as http, client() as other:
            assert (await http.get(URL)).status_code == 401
            ident, headers = await provision(http, "alice")
            _, foreign = await provision(other, "bob")
            assert (await other.get(URL, params={"application_id": ident})).status_code == 404
            for invalid in [
                {"minutes": 0},
                {"minutes": 10},
                {"k": 101},
                {"k": 0},
                {"metric": "bogus"},
                {"start": "2024-02-01"},
                {"minutes": 5, "end": "2024-02-01"},
            ]:
                assert (await http.get(URL, params=invalid)).status_code == 422
            events = [
                {
                    **EVENT,
                    "event_id": str(i),
                    "timestamp": (NOW - timedelta(minutes=age)).isoformat() + "Z",
                    "level": level,
                    "message": f"User {i} not found",
                    "status_code": status,
                    "metadata": {"endpoint": endpoint},
                    "response_time_ms": ms,
                    "service": "worker",
                }
                for i, (age, level, status, endpoint, ms) in enumerate(
                    [
                        (1, "ERROR", 404, "/users/{id}", 0),
                        (5, "CRITICAL", 404, "/users/{id}", 10),
                        (3, "INFO", 503, "/checkout", 22),
                        (2, "WARNING", 200, "/secret?token=abc", 90),
                        (6, "ERROR", 500, "/other", 30),
                        (0, "ERROR", 500, "/other", 90),
                        (11, "ERROR", 500, "/other", 90),
                    ]
                )
            ]
            for token in (foreign, headers):
                assert (await http.post(PATH + "/bulk", headers=token, json=events)).json()[
                    "inserted"
                ] == 7
            await app.state.log_worker.queue.join()
            for minutes in (5, 15, 60, 1440, 10080):
                data = (await http.get(URL, params={"minutes": minutes})).json()
                assert data["total"] == (2 if minutes == 5 else 4)
            for metric, total in [
                ("errors", 2),
                ("applications", 2),
                ("services", 2),
                ("http", 3),
                ("endpoints", 3),
            ]:
                params = {"minutes": 5, "metric": metric, "k": 10}
                monkeypatch.setattr(ranking_queries, "MAX_EVENTS", 4096)
                small = (await http.get(URL, params=params)).json()
                monkeypatch.setattr(ranking_queries, "MAX_EVENTS", 1)
                large = (await http.get(URL, params=params)).json()
                assert small.pop("engine") == "heap" and large.pop("engine") == "sqlite"
                assert small == large
                assert small["total"] == total
                assert len(small["windows"]) == 7
                items = small["items"]
                if metric == "errors":
                    assert items[0]["count"] == 2 and items[0]["label"] == "User <ID> not found"
                    assert small["windows"][0]["count"] == 1
                if metric == "endpoints":
                    assert [e["average_ms"] for e in items] == [22, 5]
                if metric == "http":
                    assert [e["label"] for e in items] == ["HTTP 404", "HTTP 503"]
            calendar = (
                await http.get(URL, params={"start": "2024-02-01", "end": "2024-02-01"})
            ).json()
            assert calendar["engine"] == "sqlite" and calendar["total"] == 5
            records = (await http.get(PATH, params={"application_id": ident})).json()
            assert {r["message"] for r in records} == {e["message"] for e in events}

    asyncio.run(run())
