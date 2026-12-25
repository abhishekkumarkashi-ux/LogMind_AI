from collections import Counter
from datetime import datetime, timedelta
from math import ceil, isfinite
from statistics import fmean

from sqlalchemy import func, select

from app.models.logs import Log

MIN_WINDOWS = 60
MAX_WINDOWS = 1440
MAX_ROWS = 50000
NAMES = (
    "log_count",
    "error_count",
    "error_rate",
    "warning_count",
    "critical_count",
    "average_ms",
    "p95_ms",
    "cpu_percent",
    "memory_percent",
    "request_rate",
    "db_latency_ms",
    "unique_errors",
)
EXTRA = ("cpu_percent", "memory_percent", "request_rate", "db_latency_ms")


def minute(t: datetime):
    return t.replace(second=0, microsecond=0)


class Bucket:
    def __init__(self):
        self.counts = Counter()
        self.fingerprints = set()
        self.times = []
        self.extra = {k: [] for k in EXTRA}
        self.datasets = set()
        self.labels = set()

    def add(self, row):
        self.counts[row.level] += 1
        if row.level in ("CRITICAL", "ERROR") and row.fingerprint:
            self.fingerprints.add(row.fingerprint)
        if row.response_time_ms is not None:
            self.times.append(row.response_time_ms)
        for key in EXTRA:
            value = getattr(row, key)
            if (
                type(value) in (float, int)
                and isfinite(value)
                and 0 <= value <= (100 if key.endswith("_percent") else 1e12)
            ):
                self.extra[key].append(value)
        self.datasets.add(row.dataset)
        self.labels.add(row.truth)

    def finish(self, at):
        self.times.sort()
        n = sum(self.counts.values())
        errors = self.counts["ERROR"] + self.counts["CRITICAL"]
        values = [
            n,
            errors,
            100 * errors / n,
            self.counts["WARNING"],
            self.counts["CRITICAL"],
            fmean(self.times) if self.times else None,
            self.times[ceil(0.95 * len(self.times)) - 1] if self.times else None,
            *(fmean(data) if data else None for data in self.extra.values()),
            len(self.fingerprints),
        ]
        if len(self.datasets) != 1:
            raise ValueError("Mixed datasets in an application window.")
        dataset = next(iter(self.datasets))
        if dataset is not None and (
            not isinstance(dataset, str)
            or not dataset.startswith("synthetic-")
            or len(dataset) > 100
        ):
            raise ValueError("Invalid synthetic dataset identifier.")
        truth = next(iter(self.labels)) if len(self.labels) == 1 else None
        return dict(
            at=at.isoformat(),
            values=values,
            dataset=dataset,
            label=truth if truth in (0, 1) else None,
        )


async def extract(db, app_id, now, after=None):
    """Stream projections. Discard the incomplete boundary bucket on row truncation."""
    end = minute(now)
    lower = after + timedelta(minutes=1) if after else end - timedelta(days=30)
    fields = [
        func.json_extract(
            Log.metadata_json, "$." + ("logmind_" if k in ("dataset", "truth") else "") + k
        ).label(k)
        for k in (*EXTRA, "dataset", "truth")
    ]
    order = Log.timestamp.asc() if after else Log.timestamp.desc()
    query = (
        select(Log.timestamp, Log.level, Log.fingerprint, Log.response_time_ms, *fields)
        .where(Log.application_id == app_id, Log.timestamp >= lower, Log.timestamp < end)
        .order_by(order)
        .limit(MAX_ROWS + 1)
        .execution_options(yield_per=256)
    )
    rows = await db.stream(query)
    windows = []
    bucket = Bucket()
    at = None
    try:
        async for index, row in enumerate_rows(rows):
            stamp = minute(row.timestamp)
            if stamp != at:
                if at is not None:
                    windows.append(bucket.finish(at))
                    if len(windows) >= (120 if after else MAX_WINDOWS):
                        break
                at = stamp
                bucket = Bucket()
            if index >= MAX_ROWS:
                if not windows:
                    raise ValueError("A minute exceeds the 50,000 event safety limit.")
                break
            if row.level in ("ERROR", "CRITICAL") and row.fingerprint is None:
                if after:
                    break
                raise ValueError(
                    "Error fingerprints are still processing. Try training again shortly."
                )
            bucket.add(row)
        else:
            if at is not None:
                windows.append(bucket.finish(at))
    finally:
        await rows.close()
    return windows if after else windows[::-1]


async def enumerate_rows(rows):
    index = 0
    async for row in rows:
        yield index, row
        index += 1
