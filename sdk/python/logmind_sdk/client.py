import atexit
import json
import math
import random
import sqlite3
import sys
import threading
import time
from collections import deque
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urlsplit

from .events import encode, event
from .redaction import redact
from .spool import Spool

_local = threading.local()
MAX_BODY = 524288


class LogMind:
    """One bounded FIFO and one sender per client. No network I/O on logging callers."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "http://127.0.0.1:8010",
        service: str | None = None,
        *,
        batch_size: int = 25,
        capacity: int = 500,
        flush_interval: float = 1,
        timeout: float = 3,
        max_retries: int = 3,
        backoff: float = 0.25,
        heartbeat_interval: float | None = None,
        system_metrics: bool = False,
        spool_path=None,
    ):
        url = urlsplit(base_url)
        if (
            not url.hostname
            or url.username is not None
            or url.path not in ("", "/")
            or url.query
            or url.fragment
            or not (
                url.scheme == "https"
                or (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1"))
            )
        ):
            raise ValueError("Use a loopback HTTP or HTTPS origin")
        if not api_key or not api_key.isascii() or not api_key.isprintable():
            raise ValueError("Provide an API key")
        if service is not None and (
            not service.strip() or len(service) > 100 or redact(service) != service
        ):
            raise ValueError("Provide a registered service name")
        if (
            any(type(n) is not int for n in (batch_size, capacity, max_retries))
            or not 1 <= batch_size <= 100
            or not 1 <= capacity <= 10000
            or not 0 <= max_retries <= 8
        ):
            raise ValueError("Invalid batch size, capacity or retry count")
        intervals = [timeout, flush_interval, backoff]
        if heartbeat_interval is not None:
            if heartbeat_interval < 1:
                raise ValueError("Heartbeat interval must be at least one second")
            intervals.append(heartbeat_interval)
        for interval in intervals:
            if not math.isfinite(interval) or not 0 < interval <= 86400:
                raise ValueError("Intervals must be positive and at most one day")
        self._connection = HTTPSConnection if url.scheme == "https" else HTTPConnection
        self._host, self._port, self._key = url.hostname, url.port, api_key
        self._service = service.strip() if service else None
        self._batch_size = batch_size
        self._capacity = capacity
        self._interval = flush_interval
        self._timeout = timeout
        self._retries = max_retries
        self._backoff = backoff
        self._heartbeat = heartbeat_interval
        self._metrics = system_metrics
        self._cv = threading.Condition()
        self._queue = deque()
        self._closed = False
        self._completed = self._target = 0
        self._stats = dict(
            accepted=0,
            sent=0,
            duplicates=0,
            failed=0,
            dropped=0,
            retries=0,
            heartbeats=0,
            heartbeat_failures=0,
            metrics_failures=0,
        )
        self._spool = None
        if spool_path is not None:
            self._spool = Spool(spool_path, (base_url, self._service, api_key), capacity)
            for body in self._spool.recover():
                self._queue.append((time.monotonic(), body))
            self._stats.update(
                accepted=len(self._queue), recovered=len(self._queue), spool_errors=0
            )
            self._target = len(self._queue)
        self._worker = threading.Thread(target=self._run, name="logmind-sender", daemon=True)
        self._worker.start()
        atexit.register(self.close)

    @property
    def stats(self):
        with self._cv:
            return {**self._stats, "pending": self._stats["accepted"] - self._completed}

    def _count(self, key, n=1):
        with self._cv:
            self._stats[key] += n

    def _enqueue(self, body):
        with self._cv:
            if self._closed or self._stats["accepted"] - self._completed >= self._capacity:
                self._count("dropped")
                return False
            if self._spool and body is not None:
                try:
                    if not self._spool.append(body):
                        self._count("dropped")
                        return False
                except sqlite3.Error:
                    self._count("spool_errors")
                    self._count("dropped")
                    return False
            self._queue.append((time.monotonic(), body))
            self._count("accepted")
            self._cv.notify_all()
            return True

    def log(self, level, message, **fields):
        if getattr(_local, "busy", False):
            self._count("dropped")
            return None
        _local.busy = True
        try:
            identifier, body = event(level.upper(), message, self._service, **fields)
            if len(body) > MAX_BODY - 2:
                raise ValueError("Event too large")
            return identifier if self._enqueue(body) else None
        except Exception:
            self._count("dropped")
            return None
        finally:
            _local.busy = False

    def debug(self, message, **fields):
        return self.log("DEBUG", message, **fields)

    def info(self, message, **fields):
        return self.log("INFO", message, **fields)

    def warning(self, message, **fields):
        return self.log("WARNING", message, **fields)

    def error(self, message, **fields):
        return self.log("ERROR", message, **fields)

    def critical(self, message, **fields):
        return self.log("CRITICAL", message, **fields)

    def exception(self, message, **fields):
        fields["exc_info"] = sys.exc_info()
        return self.error(message, **fields)

    def heartbeat(self):
        return self._enqueue(None)

    def _post(self, path, body):
        conn = self._connection(self._host, self._port, timeout=self._timeout)
        try:
            conn.request(
                "POST",
                "/api/v1/" + path,
                body,
                {"Content-Type": "application/json", "X-API-Key": self._key},
            )
            response = conn.getresponse()
            payload = response.read(16384)
            return response.status, json.loads(payload) if 200 <= response.status < 300 else {}
        finally:
            conn.close()

    def _deliver(self, items):
        ping = items[0] is None
        path = "heartbeat" if ping else "logs/bulk"
        body = encode({"service": self._service}) if ping else b"[" + b",".join(items) + b"]"
        for attempt in range(self._retries + 1):
            try:
                status, receipt = self._post(path, body)
                if 200 <= status < 300:
                    if ping:
                        if not receipt.get("received_at"):
                            raise ValueError
                        self._count("heartbeats")
                    else:
                        inserted, duplicates = receipt["inserted"], receipt["duplicates"]
                        if (
                            type(inserted) is not int
                            or type(duplicates) is not int
                            or min(inserted, duplicates) < 0
                            or inserted + duplicates != len(items)
                        ):
                            raise ValueError
                        self._count("sent", inserted)
                        self._count("duplicates", duplicates)
                    return True
                if status not in (408, 425, 429) and status < 500:
                    break
            except Exception:
                # The server may have committed. Retry the same serialized event IDs.
                pass
            if attempt < self._retries:
                self._count("retries")
                delay = min(10, self._backoff * 2**attempt)
                time.sleep(random.uniform(delay / 2, delay))
        self._count("heartbeat_failures" if ping else "failed", len(items))

    def _next(self, deadline):
        with self._cv:
            while True:
                now = time.monotonic()
                if self._closed and not self._queue:
                    return []
                if deadline is not None and now >= deadline and not self._closed:
                    return None
                wait = None if deadline is None else deadline - now
                if self._queue:
                    first, body = self._queue[0]
                    if body is None:
                        self._queue.popleft()
                        return [None]
                    remaining = self._interval - (now - first)
                    if (
                        self._closed
                        or self._target > self._completed
                        or remaining <= 0
                        or len(self._queue) >= min(self._batch_size, self._capacity)
                    ):
                        batch = []
                        size = 2
                        while self._queue and len(batch) < self._batch_size:
                            body = self._queue[0][1]
                            if body is None or size + len(body) > MAX_BODY:
                                break
                            batch.append(self._queue.popleft()[1])
                            size += len(body) + 1
                        return batch
                    wait = remaining if wait is None else min(wait, remaining)
                self._cv.wait(wait)

    def _periodic(self):
        if self._heartbeat is not None:
            self._deliver([None])
        if self._metrics:
            try:
                import psutil

                _, body = event(
                    "INFO",
                    "System metrics",
                    self._service,
                    metadata={
                        "cpu_percent": psutil.cpu_percent(interval=0.1),
                        "memory_percent": psutil.virtual_memory().percent,
                    },
                )
                self._deliver([body])
            except Exception:
                self._count("metrics_failures")

    def _run(self):
        _local.busy = True
        interval = self._heartbeat or (30 if self._metrics else None)
        deadline = time.monotonic() if interval else None
        while True:
            batch = self._next(deadline)
            if batch is None:
                self._periodic()
                deadline = time.monotonic() + interval
            elif batch:
                delivered = self._deliver(batch)
                with self._cv:
                    if self._spool and batch[0] is not None:
                        try:
                            self._spool.finish(len(batch), delivered)
                        except sqlite3.Error:
                            self._count("spool_errors")
                    self._completed += len(batch)
                    self._cv.notify_all()
            else:
                if self._spool:
                    self._spool.db.close()
                return

    def flush(self, timeout: float = 5) -> bool:
        with self._cv:
            target = self._target = self._stats["accepted"]
            self._cv.notify_all()
            return self._cv.wait_for(lambda: self._completed >= target, timeout)

    def close(self, timeout: float = 5) -> bool:
        with self._cv:
            self._closed = True
            self._cv.notify_all()
        if threading.current_thread() is self._worker:
            return False
        self._worker.join(timeout)
        if self._worker.is_alive():
            return False
        atexit.unregister(self.close)
        return True

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
