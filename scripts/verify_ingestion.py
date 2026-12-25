"""Exercise the Windows lifecycle with synthetic data in an isolated temporary database."""

import csv
import os
import secrets
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import httpx

ROOT = Path(__file__).resolve().parent.parent
ORIGIN = "http://localhost:5175"
WRITE = {"Origin": ORIGIN, "X-LogMind-Request": "1"}


def lifecycle(action: str, env: dict[str, str]) -> None:
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "scripts" / f"{action}.ps1"),
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )


def verify_search(http: httpx.Client, app_id: int, expected: set[str]) -> None:
    filters = {"application_id": app_id, "q": "verified item", "level": "INFO"}
    start = perf_counter()
    page = http.get("logs/search", params=filters).raise_for_status().json()
    elapsed = (perf_counter() - start) * 1000
    if len(page["items"]) != 25 or not page["next_cursor"]:
        raise RuntimeError("Missing search results")
    print(f"First page via {page['engine']} in {elapsed:.1f} ms")
    with http.stream(
        "GET", "logs/export", params={**filters, "format": "csv"}
    ) as response:
        response.raise_for_status()
        ids = [row["event_id"] for row in csv.DictReader(response.iter_lines())]
    if len(ids) != len(expected) or set(ids) != expected:
        raise RuntimeError("CSV mismatch")
    # This isolated dataset contains exactly 1,000 short events.
    rows = (
        http.get("logs/export", params={**filters, "format": "json"})
        .raise_for_status()
        .json()
    )
    if ids != [row["event_id"] for row in rows]:
        raise RuntimeError("JSON and CSV order mismatch")
    print("Verified 1,000 ordered IDs in each export.")


def exercise(env: dict[str, str]) -> None:
    with httpx.Client(
        base_url="http://127.0.0.1:8010/api/v1/", timeout=20, trust_env=False
    ) as http:
        lifecycle("start", env)
        try:
            http.post(
                "auth/register",
                headers=WRITE,
                json={
                    "full_name": "Smoke test",
                    "email": "restart@example.org",
                    "password": secrets.token_urlsafe(24),
                },
            ).raise_for_status()
            app_id = (
                http.post(
                    "applications", headers=WRITE, json={"name": "Restart verification"}
                )
                .raise_for_status()
                .json()["id"]
            )
            issued = (
                http.post(
                    f"applications/{app_id}/keys",
                    headers=WRITE,
                    json={"key_name": "temporary"},
                )
                .raise_for_status()
                .json()
            )
            headers = {"X-API-Key": issued["api_key"]}
            start = perf_counter()
            for batch in range(10):
                events = [
                    {
                        "event_id": f"smoke-{i}",
                        "level": "INFO",
                        "message": f"Verified item {i}",
                        "response_time_ms": i,
                        "metadata": {"endpoint": f"/group/{i % 50}"},
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                    for i in range(batch * 100, (batch + 1) * 100)
                ]
                receipt = (
                    http.post("logs/bulk", headers=headers, json=events)
                    .raise_for_status()
                    .json()
                )
                if receipt["inserted"] != 100:
                    raise RuntimeError("Unexpected batch count")
            print(
                f"1,000 synthetic events committed in {perf_counter() - start:.3f} seconds",
                flush=True,
            )
        finally:
            lifecycle("stop", env)
        lifecycle("start", env)
        try:
            replay = (
                http.post("logs/bulk", headers=headers, json=events)
                .raise_for_status()
                .json()
            )
            if replay["duplicates"] != 100 or replay["inserted"] != 0:
                raise RuntimeError("Replay changed stored rows")
            query = {"application_id": app_id, "limit": 100}
            seen = set()
            for _ in range(11):
                rows = http.get("logs", params=query).raise_for_status().json()
                if not rows:
                    break
                for row in rows:
                    if not row["fingerprint"]:
                        raise RuntimeError("Unprocessed row after restart")
                    seen.add(row["event_id"])
                query["before_id"] = rows[-1]["id"]
            verify_search(http, app_id, seen)
            start = perf_counter()
            report = (
                http.get("analytics/overview", params={"application_id": app_id})
                .raise_for_status()
                .json()
            )
            elapsed = (perf_counter() - start) * 1000
            if (
                report["total"] != 1000
                or report["levels"]["INFO"] != 1000
                or sum(point["total"] for point in report["trends"]) != 1000
                or report["errors"] != 0
                or report["latency"] != {"samples": 1000, "average_ms": 499.5, "p95_ms": 949}
            ):
                raise RuntimeError("Dashboard does not match stored events after restart")
            print(f"Verified 1,000-event analytics including P95 in {elapsed:.1f} ms")
            start = perf_counter()
            ranks = http.get(
                "analytics/rankings",
                params={"application_id": app_id, "metric": "endpoints", "k": 25},
            ).raise_for_status().json()
            elapsed = (perf_counter() - start) * 1000
            actual = [(r["key"], r["count"], r["average_ms"]) for r in ranks["items"]]
            expected = [(f"/group/{i}", 20, 475 + i) for i in range(49, 24, -1)]
            if actual != expected or ranks["total"] != 1000 or ranks["engine"] != "heap":
                raise RuntimeError("Unexpected endpoint ranking after restart")
            print(f"Verified Top 25 of 50 endpoints after restart in {elapsed:.1f} ms")
            if seen != {f"smoke-{i}" for i in range(1000)}:
                raise RuntimeError("Unexpected event IDs after restart")
            print(
                "Verified 1,000 fingerprints after restart, 100 duplicates, no missing IDs."
            )
        finally:
            lifecycle("stop", env)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="LogMind-verify-") as folder:
        exercise(
            {
                **os.environ,
                "LOGMIND_DATA_DIR": folder,
                "VITE_API_TARGET": "http://127.0.0.1:8010",
            }
        )
