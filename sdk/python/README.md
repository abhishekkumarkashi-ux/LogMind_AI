# LogMind Python SDK

Install from the LogMind AI repository root with Python 3.11 or newer. The base package has no runtime dependencies.

```powershell
py -3.12 -m venv .runtime\client
$python = ".\.runtime\client\Scripts\python.exe"
& $python -m pip install .\sdk\python
# For the optional FastAPI and psutil integrations
& $python -m pip install ".\sdk\python[fastapi,metrics]"
```

Register an application at http://localhost:5175/applications and generate an application key. Supply LOGMIND_API_KEY in your client process environment using your secret manager. Keep it out of source control, terminal history and Vite. Register any named service first. The examples use LOGMIND_SERVICE when provided and otherwise send application events. LOGMIND_BASE_URL defaults to http://127.0.0.1:8010. Use only a trusted LogMind server. Remote HTTP and redirects are disabled.

```python
import os
from logmind_sdk import LogMind

with LogMind(api_key=os.environ["LOGMIND_API_KEY"], service="backend") as logger:
    logger.heartbeat()
    logger.info("Application started", metadata={"release": "local"})
    logger.warning("High memory usage")
    logger.error("Database connection failed")
    logger.critical("Application unavailable")
print(logger.stats)
```

Run the basic example with `& $python sdk/python/examples/basic.py`. Open Live Logs, select your application and inspect its heartbeat in Applications. All examples submit actual events to the configured application. Use a dedicated test application.

## Delivery and failures

Create one client per process after forking. Construction validates configuration. Logging calls return the queued event ID or None when dropped. Provide a unique event_id for explicit deduplication. Pass an aware datetime as timestamp to record an earlier event. Supported fields include request_id, trace_id, span_id, status_code, response_time_ms, environment, source, error_type, metadata and stack_trace. Extra keyword fields become metadata. Use JSON values and keep metadata under 16 KiB. Messages and traces are redacted and truncated to 8,192 and 16,384 characters respectively. Use exception() inside an except block.

The background sender batches up to batch_size (default 25, range 1–100) or 512 KiB. flush_interval defaults to one second. capacity defaults to 500 accepted items including in-flight requests, configurable from 1 to 10,000. A full buffer drops the newest item. timeout is the socket operation timeout in seconds (default 3). Transient failures retry up to max_retries (default 3, maximum 8) with exponential jitter starting at backoff (default 0.25 seconds), capped at 10 seconds. Permanent rejections fail the batch. The default buffer is in memory. A crash can lose queued events.

### Optional crash recovery

Set `spool_path` to a dedicated SQLite file in an existing private local directory. For example, on Windows after project setup use the following configuration.

```python
from pathlib import Path
import os
from logmind_sdk import LogMind

spool = Path(os.environ["LOCALAPPDATA"]) / "LogMindAI" / "orders.sqlite3"
with LogMind(os.environ["LOGMIND_API_KEY"], spool_path=spool) as client:
    client.info("Order accepted")
    client.flush()
    print(client.stats)
```

The client synchronously commits each accepted log before returning its ID. Network delivery remains asynchronous. On restart it retries unacknowledged logs in order using their original IDs. A valid inserted or duplicate receipt clears the corresponding rows. Heartbeats and periodic system metrics are ephemeral. Check `recovered`, `spool_errors`, `failed` and `dropped`. A failed batch stays on disk until the client reopens. Retained events consume capacity, so permanent errors can eventually block new admissions. Resolve rejected payloads or configuration before retrying.

The file is exclusive to one client, server URL, service and API key. Drain it before rotating keys. Use a separate file per process and a new file after rotation. Redacted event data is stored in plaintext with a destination fingerprint. Protect the file and its journal with OS permissions and keep them outside synced folders. The API key itself is not stored as a configuration value.

flush(timeout=5) waits for earlier accepted items to finish. close(timeout=5) stops admission, drains the queue and waits for the sender. A false result means the wait timed out. A completed wait does not guarantee delivery. Inspect stats for sent, duplicates, dropped, failed, retries, pending, heartbeats, heartbeat_failures and metrics_failures. Failed delivery can be ambiguous after a lost server response. Reuse the original ID if resending the same event.

heartbeat() queues one explicit signal. heartbeat_interval=30 enables periodic heartbeats. system_metrics=True emits CPU and memory percentages as structured INFO events using psutil every heartbeat interval or 30 seconds. Sampling is off by default. Metrics are stored as logs and appear in log totals. Heartbeats use the dedicated API. Periodic work runs on the same sender, so long retries can delay it.

## Integrations

Attach LogMindHandler(client) to a Python logger and pass structured fields as extra={"metadata": {...}}. Remove the handler before closing the client. LogMindMiddleware records HTTP method, route template, status, latency and uncaught exceptions. It leaves errors for the host to handle. Never include secrets in messages, exception text or metadata. Pattern-based redaction has limits.

From the repository root run these independent examples using the client environment.

```powershell
& $python sdk/python/examples/basic.py
& $python sdk/python/examples/inference.py
& $python sdk/python/examples/v_shield.py
& $python sdk/python/examples/nexus_ai.py
& $python -m uvicorn fastapi_app:app --app-dir sdk/python/examples --host 127.0.0.1 --port 8020
```

For the last example open http://127.0.0.1:8020/items/42 and inspect /items/{item_id} in endpoint rankings. Stop with Ctrl+C. Keep the sample middleware off LogMind's own ingestion API to prevent self-reporting.
