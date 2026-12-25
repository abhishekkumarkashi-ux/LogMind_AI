"""Opt-in, entirely synthetic minute scenarios. No connections on import."""

import argparse
import json
import os
import random
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

APPS = [
    "V-SHIELD Demo",
    "NEXUS-AI Demo",
    "Payment Service Demo",
    "Authentication Service Demo",
    "E-Commerce Demo",
]
SCENARIOS = (
    "normal",
    "latency",
    "timeout",
    "memory",
    "auth_failure",
    "outage",
    "error_spike",
    "recovery",
)


def generate(start, minutes, seed=42, app=APPS[2], rate=10, forced=None):
    rng = random.Random(seed)
    for step in range(minutes):
        # Variable normal traffic for the first 80%, labeled episodes in the holdout.
        offset = step - minutes * 4 // 5
        scenario = forced or (
            "normal"
            if offset < 0 or offset % 5 < 2
            else "recovery"
            if offset % 5 == 4
            else SCENARIOS[1 + (offset // 5) % 6]
        )
        abnormal = scenario not in ("normal", "recovery")
        n = max(1, rate + rng.randint(-2, 2))
        if scenario == "error_spike":
            n *= 3
        for j in range(n):
            ms = rng.randint(40, 150)
            level = rng.choices(["INFO", "WARNING", "ERROR"], weights=[95, 4, 1])[0]
            status = 500 if level == "ERROR" else 200
            db = rng.randint(2, 25)
            cpu = rng.randint(15, 55)
            memory = rng.randint(40, 65)
            if scenario == "latency":
                ms += 4500
                cpu = 98
            elif scenario == "timeout":
                level, status, db, ms = "ERROR", 504, 4500, 5100
            elif scenario == "memory":
                memory, cpu, ms = 99, 96, 1200
            elif scenario == "auth_failure":
                level, status = "WARNING", 401
            elif scenario == "outage":
                level, status, ms = "CRITICAL", 503, 9000
            elif scenario == "error_spike":
                level, status, cpu = "ERROR", 500, 95
            stamp = start + timedelta(minutes=step, seconds=59 * j / n)
            yield dict(
                event_id=f"sim-{seed}-{int(start.timestamp())}-{step}-{j}",
                timestamp=stamp.isoformat(),
                level=level,
                status_code=status,
                message=f"[SYNTHETIC] {app} {scenario} sample {j}",
                source="synthetic",
                response_time_ms=ms,
                metadata=dict(
                    logmind_dataset=f"synthetic-{app}-{seed}",
                    logmind_truth=abnormal,
                    scenario=scenario,
                    cpu_percent=cpu,
                    memory_percent=memory,
                    request_rate=n / 60,
                    db_latency_ms=db,
                    endpoint="/demo/{id}",
                ),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", choices=APPS, default=APPS[2])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--minutes", type=int, default=150)
    parser.add_argument("--rate", type=int, default=10, help="Base events per simulated minute")
    parser.add_argument("--scenario", choices=SCENARIOS)
    parser.add_argument("--gap", type=int, default=0, help="End this many minutes before now")
    dest = parser.add_mutually_exclusive_group(required=True)
    dest.add_argument("--output", type=Path)
    dest.add_argument(
        "--send", action="store_true", help="Use a dedicated demo application's API key"
    )
    args = parser.parse_args()
    if not 1 <= args.minutes <= 1440 or not 3 <= args.rate <= 30 or not 0 <= args.gap <= 1440:
        parser.error("Choose 1–1440 minutes, rate 3–30, gap 0–1440.")
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(
        minutes=args.minutes + args.gap
    )
    rows = generate(start, args.minutes, args.seed, args.app, args.rate, args.scenario)
    if args.output:
        with args.output.open("x", encoding="utf8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")
        return
    from http.client import HTTPConnection

    key = os.environ["LOGMIND_DEMO_API_KEY"]

    def send(batch):
        conn = HTTPConnection("127.0.0.1", 8010, timeout=10)
        try:
            conn.request(
                "POST",
                "/api/v1/logs/bulk",
                json.dumps(batch),
                {"X-API-Key": key, "Content-Type": "application/json"},
            )
            result = conn.getresponse()
            if result.status != 200:
                raise RuntimeError(f"Batch rejected: HTTP {result.status}")
            print("Synthetic events inserted:", json.loads(result.read())["inserted"])
        finally:
            conn.close()

    batch = []
    for row in rows:
        batch.append(row)
        if len(batch) == 100:
            send(batch)
            batch = []
            time.sleep(0.25)
    if batch:
        send(batch)


if __name__ == "__main__":
    main()
