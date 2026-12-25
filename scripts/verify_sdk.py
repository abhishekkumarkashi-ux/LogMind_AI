"""Exercise the installed SDK against LogMind using a disposable data directory."""

import asyncio
from importlib.util import find_spec
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
from verify_ingestion import ROOT, WRITE, lifecycle

EXAMPLES = ROOT / "sdk" / "python" / "examples"


async def verify_middleware():
    # Use the project's FastAPI and the same installed SDK as the standalone examples.
    import fastapi_app

    async with fastapi_app.lifespan(fastapi_app.app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=fastapi_app.app),
            base_url="http://localhost",
        ) as http:
            response = await http.get("/items/42?private=omitted")
            assert response.json() == {"item_id": 42}


def exercise(python: Path):
    site = subprocess.check_output(
        [
            python,
            "-I",
            "-c",
            "import logmind_sdk, pathlib; print(pathlib.Path(logmind_sdk.__file__).parents[1])",
        ],
        text=True,
    ).strip()
    if Path(site).name != "site-packages":
        raise RuntimeError("Install the client package in a virtual environment first")
    print("Using installed SDK from", site)
    sys.path.extend([site, str(EXAMPLES)])
    from logmind_sdk import LogMind

    with tempfile.TemporaryDirectory(prefix="LogMind-sdk-") as folder:
        env = {
            **os.environ,
            "LOGMIND_DATA_DIR": folder,
            "VITE_API_TARGET": "http://127.0.0.1:8010",
        }
        origin = "http://127.0.0.1:8010"
        lifecycle("start", env)
        try:
            with httpx.Client(
                base_url=origin + "/api/v1/", timeout=15, trust_env=False
            ) as http:
                http.post(
                    "auth/register",
                    headers=WRITE,
                    json={
                        "full_name": "SDK test",
                        "email": "sdk@example.org",
                        "password": os.urandom(24).hex(),
                    },
                ).raise_for_status()
                app = (
                    http.post("applications", headers=WRITE, json={"name": "SDK check"})
                    .raise_for_status()
                    .json()
                )
                path = "applications/" + str(app["id"])
                http.post(
                    path + "/services", headers=WRITE, json={"service_name": "backend"}
                ).raise_for_status()
                token = (
                    http.post(
                        path + "/keys", headers=WRITE, json={"key_name": "temporary"}
                    )
                    .raise_for_status()
                    .json()["api_key"]
                )
                os.environ.update(
                    LOGMIND_API_KEY=token,
                    LOGMIND_SERVICE="backend",
                    LOGMIND_BASE_URL=origin,
                )
                for name in ("basic", "inference", "v_shield", "nexus_ai"):
                    subprocess.run(
                        [python, EXAMPLES / (name + ".py")],
                        check=True,
                        timeout=40,
                        cwd=folder,
                    )
                asyncio.run(verify_middleware())
                with LogMind(token, service="backend", batch_size=2) as sdk:
                    for _ in range(2):
                        sdk.info(
                            "SDK delivery",
                            event_id="stable",
                            metadata={"token": "hidden"},
                        )
                    assert sdk.flush(10)
                assert sdk.stats["sent"] == sdk.stats["duplicates"] == 1
                assert not sdk.stats["failed"]
                metrics = find_spec("psutil") is not None
                if metrics:
                    with LogMind(
                        token, service="backend", system_metrics=True
                    ) as sampler:
                        sampler.heartbeat()
                        assert sampler.flush(10)
                    assert sampler.stats["sent"] == 1
                rows = (
                    http.get("logs", params={"application_id": app["id"]})
                    .raise_for_status()
                    .json()
                )
                assert len(rows) == 9 + int(metrics) and all(
                    r["service"] == "backend" for r in rows
                )
                details = [
                    http.get("logs/" + str(r["id"])).raise_for_status().json()
                    for r in rows
                ]
                assert any(
                    d["stack_trace"] and d["error_type"] == "ValueError"
                    for d in details
                )
                assert any(d["metadata"].get("token") == "[REDACTED]" for d in details)
                assert any(
                    d["metadata"].get("endpoint") == "/items/{item_id}"
                    and d["status_code"] == 200
                    and d["response_time_ms"] >= 0
                    for d in details
                )
                if metrics:
                    sample = next(
                        d["metadata"]
                        for d in details
                        if d["message"] == "System metrics"
                    )
                    assert all(
                        0 <= sample[key] <= 100
                        for key in ("memory_percent", "cpu_percent")
                    )
                    print("Verified live psutil sampling through ingestion.")
                assert "private=omitted" not in str(details)
                service = http.get(path + "/services").raise_for_status().json()[0]
                assert service["status"] == "connected"
                print(
                    f"Five examples verified, {len(rows)} records, one duplicate, service connected."
                )
        finally:
            lifecycle("stop", env)


if __name__ == "__main__":
    exercise(Path(sys.argv[1]).resolve())
