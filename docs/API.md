# HTTP checks

Both GET endpoints return JSON with UTC checked_at and disable caching. No account is required. These diagnostic routes are intended for loopback only.

| Path | Success | Failure |
|---|---|---|
| /health | 200 and status ok when the API responds | Connection failure if server is down |
| /health/ready | 200 and status ready with revision, journal, foreign_keys, fts5 and installed_at | 503 and status unavailable with incomplete fields when checks fail |

Readiness requires the current migration head, installation record, WAL and foreign keys. FTS5 is a capability flag. Search is scheduled for phase 5. Logs on the backend contain diagnostics. Clients do not receive database exception text.

Interactive schema lives at /docs on the API server and JSON at /openapi.json.

## Phase 2 account endpoints

Use /api/v1/auth as the prefix. Browser POST requests send JSON, X-LogMind-Request set to 1 and an Origin of http://localhost:5175 or http://127.0.0.1:8010. Use the Vite origin consistently in the UI. Direct Swagger sessions use a different cookie host.

| Method | Path | Body or access | Response |
|---|---|---|---|
| POST | /register | full_name, email, password | 201 profile and cookie |
| POST | /login | email, password | 200 profile and cookie |
| GET | /me | Active session | 200 profile |
| POST | /logout | Active session, empty JSON object | 204 and cleared cookie |
| POST | /logout-all | Active session, empty JSON object | 204, all browser sessions for this account revoked and current cookie cleared. Application keys remain active. |
| POST | /change-password | current_password, new_password | 204, sign in again |
| GET | /audit | Active admin | 200 array of own action and UTC timestamp pairs |

Profile fields are id, full_name, email and role. Error replies use a detail string. Expect 400 for an incorrect current or reused password, 401 for invalid credentials or session, 403 for role or browser guard rejection, 409 for duplicate registration, 413 for invalid length, 422 for invalid fields and 429 for throttling.

## Phase 3 registry

Prefix the following routes with /api/v1. Use the session cookie for application, key and service management. POST, PATCH and DELETE require the same browser Origin and X-LogMind-Request header as account writes. Lists return up to 20 newest records first. Supply ?offset=20 for the second page. Timestamps are UTC.

| Method | Path | Purpose |
|---|---|---|
| GET, POST | /applications | List owned records or create with name and optional environment, description, language and framework |
| GET, PATCH, DELETE | /applications/{id} | Inspect, edit supplied fields or permanently delete with all child services and keys |
| GET, POST | /applications/{id}/services | List or add with service_name and optional service_type and version |
| GET, PATCH, DELETE | /applications/{id}/services/{service_id} | Read, edit or remove a service |
| GET, POST | /applications/{id}/keys | List metadata or issue with key_name and optional expires_in_days |
| POST | /applications/{id}/keys/{key_id}/rotate | Revoke and replace an active key atomically. Send {} for a fresh 90-day lifetime or supply expires_in_days |
| DELETE | /applications/{id}/keys/{key_id} | Revoke and retain the history row |
| POST | /heartbeat | Send {} for the application or {"service":"worker"} for a registered service and its parent |

Creates and rotations return 201. Only key creation and rotation return api_key. Lifetime is 1–365 whole days. Deletes return 204. Foreign-owner or mismatched child lookups return 404. A Viewer write returns 403. Duplicate names in the same scope return 409.

Heartbeat uses X-API-Key without browser credentials. Send JSON to http://127.0.0.1:8010/api/v1/heartbeat. The server returns application_id, optional service_id and received_at. Unknown services return 404. Invalid, revoked or expired keys return 401. Explicit application IDs in the body are rejected. A shared 600 requests per minute limit returns 429 when exceeded.

```powershell
$headers = @{ 'X-API-Key' = $env:LOGMIND_API_KEY }
Invoke-RestMethod -Uri http://127.0.0.1:8010/api/v1/heartbeat -Method Post -Headers $headers -ContentType application/json -Body '{"service":"worker"}'
```

Use a secret manager to populate LOGMIND_API_KEY in the client environment. Register worker first. The app detail page includes an app-only example.

## Phase 4 log ingestion

Write requests require X-API-Key and application/json with Content-Length. No browser session is required. The API derives the application from the key. Never supply an application ID in the event.

| Endpoint | Input | Response |
|---|---|---|
| POST /api/v1/logs | One event, up to 65,536 bytes | 200 receipt after commit |
| POST /api/v1/logs/bulk | JSON array of 1–100 events, up to 524,288 bytes total | 200 receipt after one transaction |
| GET /api/v1/logs | Browser session and application_id, optional limit (1–100, default 20) and exclusive before_id | Newest arrivals first |
| GET /api/v1/logs/{log_id} | Owner's browser session | Sanitized event, metadata and derived fields |

The required fields are event_id, timestamp, level and message. Supply a timezone-aware ISO timestamp with T, starting in 1970 and at most five minutes ahead of server time. Accepted levels are DEBUG, INFO, WARNING, ERROR and CRITICAL. Messages allow 1–8,192 characters, with at least one non-space character. Optional service must already be registered. Environment defaults to the application's configured environment. Each event may include source, error_type, request_id, trace_id, span_id, response_time_ms (0–86,400,000), status_code (100–599), metadata and stack_trace (16,384 characters maximum). IDs allow letters, digits, dots, colons, underscores and hyphens up to 128 characters. Metadata accepts a JSON object up to 16 KiB in compact UTF-8 representation, depth eight and 100 entries per container. Extra fields are rejected.

```powershell
$headers = @{ 'X-API-Key' = $env:LOGMIND_API_KEY }
$event = @{
    event_id = [guid]::NewGuid().ToString()
    timestamp = [DateTime]::UtcNow.ToString('o')
    level = 'INFO'
    message = 'Client connected'
    metadata = @{ operation = 'startup' }
}
$body = $event | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8010/api/v1/logs -Headers $headers -ContentType application/json -Body $body
```

The receipt returns application_id, inserted, duplicates and ids (new database row IDs only). Reuse the identical event_id to retry the same event. Replaying the last command should return zero inserted and one duplicate. For bulk, serialize an array with ConvertTo-Json -InputObject $events -Depth 8 and send it to /api/v1/logs/bulk. The first occurrence of an event ID wins within an application. Reusing an ID with a changed payload never overwrites the original.

| Status | Client action |
|---|---|
| 401 | Check the key, expiration, revocation and owner permissions |
| 404 | Check the application, log ID and signed-in account |
| 413 | Provide a known length and split oversized requests |
| 422 | Correct validation errors or register unknown services. No partial batch writes. |
| 429, 503 | Honor Retry-After and resend the same events with bounded retries |

On a timeout the transaction may already have committed. Keep the original event IDs. The response can arrive before normalization finishes. Fetch the detail again if fingerprint is null. Use the final row ID as before_id on the next page. See the Phase 5 routes below for full-text search and exports.

## Phase 5 · Log Explorer

Use the browser session for every route in this section. Ownership applies to every result, even for admins. Omit application_id to search across your applications. A foreign application ID returns 404.

| Method and path | Purpose |
|---|---|
| GET /api/v1/logs/search | Returns items, next_cursor, keywords and engine |
| GET /api/v1/logs/export | Streams all filtered records as an attachment. Choose format=csv or format=json |
| GET /api/v1/logs/filters | List this account's named searches |
| POST /api/v1/logs/filters | Save a name and filters object. Returns 201. Duplicate names return 409 |
| DELETE /api/v1/logs/filters/{filter_id} | Remove an owned filter and return 204 |

Saved-filter changes use the usual Origin and X-LogMind-Request write guards. The saved list is limited to 50 per account. Names have an 80-character limit. Save shared criteria only, without cursor, limit or format.

| Shared parameter | Meaning |
|---|---|
| q | 1–12 alphanumeric search terms within 200 characters. Punctuation separates terms. All terms must match message text |
| application_id, service, environment, level | Exact filters, with the service name captured at ingestion |
| request_id, trace_id, fingerprint | Exact correlation fields |
| status_code | HTTP status from 100 through 599 |
| min_ms, max_ms | Inclusive response-time bounds. Rows without latency are excluded when a bound is supplied |
| start, end | Inclusive timezone-aware event times. Encode plus signs as %2B or use UTC Z |
| minutes | Rolling event-time window instead of start and end. From 1 through 525600 minutes |
| sort, order | timestamp (default), received_at, level, service, status_code or response_time_ms. Choose asc or desc (default) |

For example, GET /api/v1/logs/search?q=payment%20timeout&level=ERROR&min_ms=250&limit=25. Pass next_cursor unchanged as cursor on the next request with the same filters, sorting and limit (1–100). A null cursor ends the result. A stale or incompatible cursor returns 422. Restart the search after changing criteria.

Exports rerun the applied filters across all matching rows when the download begins. Relative windows advance with time. New records may appear since the displayed page. The JSON array includes nested metadata. CSV contains a header and serialized metadata. Formula-like cells are prefixed with an apostrophe. Export uses sanitized stored data.

## Application streams

1. POST /api/v1/streams/ticket with the session cookie, trusted Origin, X-LogMind-Request header set to 1 and JSON `{"application_id":1,"channel":"logs"}`. Use logs, metrics, alerts or incidents. The response contains a single-use ticket valid for 30 seconds.
2. Connect to /ws/logs, /ws/metrics, /ws/alerts or /ws/incidents on the same origin. Send the ticket response as the first JSON text frame within five seconds. Keep credentials out of URLs.
3. The server sends `{"type":"ready","through_id":42}`. For logs, load GET /api/v1/logs?application_id=1&through_id=42&limit=50 and reverse the descending response for first display. Skip retrieval at zero. For recovery add after_id with the previous processed ID, an exclusive lower bound. This returns ascending pages of up to 100 rows. Advance to the last returned ID until the inclusive upper bound or an empty page. Combining before_id and after_id returns 422.
4. Send `{"type":"resume","after_id":42}` within 60 seconds. Log batches contain type logs, items with up to 50 summaries, and through_id. Metrics supply received and errors counts per batch of new rows, including CRITICAL in errors. Acknowledge each with `{"type":"ack","through_id":43}` using its exact cursor. IDs are database sequence numbers and may skip other applications. For missed metric counts, aggregate the same REST log window.
5. Reply to idle ping frames with `{"type":"pong"}`. Idle interval is ten seconds. Acknowledgement deadline is 15 seconds. Close codes include 4400 for invalid frames, 4401 for invalid credentials or revoked access and 4408 for timeout. Obtain a fresh ticket on reconnect. The alert channel carries persisted transitions. Incident streams currently support authentication, readiness and heartbeat only.

## Analytics

Authenticated GET routes under /api/v1/analytics accept application_id (optional), days (1–366, default 7) or both start and end as inclusive YYYY-MM-DD dates in IST. Explicit dates take precedence. A range of one day has 24 hourly buckets. Longer ranges have daily buckets. Foreign applications return 404.

- /overview returns a single snapshot of levels, trends, total logs, error count and percentage, previous period totals, latency, active application count, application and service health and five leading error groups.
- /trends returns chronological time, total, errors, warnings, samples and average_ms. Labels are local IST.
- /top-errors returns up to five completed fingerprints in descending frequency, with count and a 160-character example from the last inserted matching event. Fingerprint breaks ties.
- /latency returns samples, average_ms and p95_ms.
- /services returns applications and services ordered by error count, then name and ID. The status field is current heartbeat state. Service statistics only attribute events linked to the registered service ID.

Error rate is 100 × (ERROR + CRITICAL) / all selected logs. It is null for an empty interval. Average and nearest-rank P95 use only non-null response_time_ms values including zeros. For N samples, select sorted position ceil(0.95 × N), starting at 1. Previous counts cover the immediately preceding equal number of full calendar days. Today may still be in progress.

## Top-K rankings

GET /api/v1/analytics/rankings requires a browser session. The optional application_id must be owned by that user. Pass k from 1 through 100 (default 5), metric (default errors) and either minutes (5, 15, 60, 1440 or 10080, default 60) or both start and end as inclusive IST dates up to 366 days. A rolling period uses the server clock. Event timestamps include the start and exclude the end.

| Metric | Group | Score |
| --- | --- | --- |
| errors | Completed normalized message and error type fingerprint across selected apps | ERROR and CRITICAL count |
| applications | Application ID | ERROR and CRITICAL count |
| services | Application ID and recorded service name | Named ERROR and CRITICAL count |
| endpoints | Application ID and metadata.endpoint | Mean response_time_ms, with sample count |
| http | HTTP response code | Count of status codes 400–599 at any level |

Supply a route template such as `"metadata":{"endpoint":"/orders/{id}"}` with a measured response_time_ms. Use paths up to 200 characters beginning with / without spaces, query strings or fragments. Send a stable template without user identifiers. A measured zero counts. Logs lacking the required fields are excluded from that metric.

The response includes engine (heap or sqlite), UTC start and end, total qualifying events, ranked items and seven overlapping windows with UTC end times and counts. The first window ends at the current start, the last at the current end. Each advances by one sixth of the period. Do not add these counts. Ties sort by ascending numeric application ID then ascending group key. Shared fingerprints and HTTP codes use the key alone. Use /top-errors for the existing dashboard's historical five examples.

## Python client

The [local SDK](../sdk/python/README.md) uses the existing X-API-Key endpoints POST /api/v1/logs/bulk and POST /api/v1/heartbeat. Batches retain their event IDs on retry. FastAPI middleware supplies status_code, response_time_ms and metadata.endpoint. Optional system metrics use INFO events with metadata.cpu_percent and metadata.memory_percent. This phase adds no database or transport schema.

## Alerts

All routes use /api/v1/alerts, the signed-in session and application ownership. Write requests also require a developer or admin role, trusted Origin, X-LogMind-Request set to 1 and JSON.

- GET /rules?application_id=1 lists up to 50 rules for the selected application. POST /rules creates a rule and evaluates it immediately. PATCH /rules/{rule_id} accepts the complete editable configuration, including the same application_id. Resolve any active alert before editing or disable the rule to close its active episode.
- GET /api/v1/alerts lists active alerts. Set history=true to include resolved alerts. Optional application_id filters the scope. Use before_id to page backward in groups of 50.
- PATCH /{alert_id}/acknowledge moves OPEN to ACKNOWLEDGED. PATCH /{alert_id}/investigate moves ACKNOWLEDGED to INVESTIGATING. PATCH /{alert_id}/resolve closes any active alert. Send an empty JSON object. Illegal transitions return 409.
- GET /summary returns active count, latest event and evaluation failure status. GET /events lists 50 newest transitions by descending ID. Use application_id or alert_id to narrow the list, before_id for older items or after_id for ascending recovery. Both cursors are exclusive.
- WS /ws/alerts uses the stream ticket protocol with channel alerts. The sequence is alert_events.id. Resume at the ready cursor after REST replay. Acknowledge each batch of up to 50 items with its through_id.

Example POST /rules body

```json
{
  "application_id": 1,
  "rule_name": "Burst of errors",
  "metric": "error_count",
  "operator": ">",
  "threshold": 100,
  "time_window_seconds": 300,
  "cooldown_seconds": 600,
  "severity": "HIGH",
  "enabled": true
}
```

Operators are > and >=. Severities are LOW, MEDIUM, HIGH and CRITICAL. Cooldown runs from the last opening for 0–604800 seconds. Event windows cover (now − window, now] and accept 5–86400 seconds. error_count includes ERROR and CRITICAL. critical_count uses only CRITICAL. error_rate uses the error count as a percentage of all events. average_ms averages non-null response times. cpu_percent and memory_percent take SDK metadata samples in [0,100]. Set a zero window for the latest sample or a positive window for sustained readings, requiring coverage of the full interval with gaps up to 90 seconds. heartbeat_age uses seconds since last heartbeat, or since rule creation until first contact. Its window is always zero. Missing measurements cannot establish a recovery. anomaly_count counts rows in `anomalies` by `detected_at` within the window.

## Machine learning

All routes require an authenticated browser session and application ownership. `POST /api/v1/ml/train` also requires a Developer or Admin role, trusted Origin, `X-LogMind-Request: 1` and a JSON body (`{}`).

| Method and path | Purpose |
|---|---|
| GET /api/v1/ml/status?application_id=1 | Returns state (`insufficient_data`, `untrained`, `training`, `trained`, `degraded`), available/minimum complete minutes, trainer availability, last scan time, error message and latest model version (without artifact) |
| POST /api/v1/ml/train?application_id=1 | Trains an Isolation Forest on the earliest 80% of complete, nonempty one-minute windows (60–1,440 windows, up to 50,000 events over the last 30 days) and evaluates on the remaining 20%. Returns 409 if training is busy, 422 on insufficient/mixed/unfingerprinted data or zero variance, 503 if `ml-venv` is missing or fails |
| GET /api/v1/ml/evaluation?application_id=1 | Lists up to 20 model versions descending by ID (`before_id` cursor supported), excluding tree artifacts |
| GET /api/v1/anomalies?application_id=1 | Lists up to 30 detected anomaly findings descending by ID (`before_id` cursor supported) with score, severity, description, deviations and evidence |

Training extracts 12 minute-level features: `log_count`, `error_count`, `error_rate`, `warning_count`, `critical_count`, `average_ms`, `p95_ms`, `cpu_percent`, `memory_percent`, `request_rate`, `db_latency_ms` and `unique_errors`. Evaluation compares the exported Isolation Forest, a 3σ baseline and the active hybrid decision and reports precision, recall, F1, false-positive rate, episodes and mean detection delay when complete synthetic labels (`metadata.logmind_truth`) are present.

## Incidents

All routes live under `/api/v1/incidents` and require an authenticated session and application ownership. Write routes require Developer or Admin role, trusted Origin, `X-LogMind-Request: 1`, and JSON.

| Method and path | Purpose |
|---|---|
| GET /summary | Counts active, resolved and human-verified incidents plus latest event |
| GET /events | Lists up to 50 immutable `incident_events` (`application_id`, `incident_id`, `after_id`, `before_id`) |
| GET "" | Lists up to 50 incidents (`application_id`, `status=ACTIVE\|OPEN\|INVESTIGATING\|MITIGATED\|RESOLVED\|ALL`, `verified_only`, `before_id`) |
| POST "" | Opens an incident (`201`) with optional `evidence` array of `{kind, ref_id, note}` validated against `application_id` |
| GET /{incident_id} | Returns full detail including `evidence[]`, newest 100 `events[]`, optional `service_name` and `verified_by_name` |
| PATCH /{incident_id} | Edits title, summary, severity, service, root cause or resolution. Changing root cause or resolution resets `solution_verified` |
| POST /{incident_id}/evidence | Attaches scoped `log`, `alert` or `anomaly` evidence (`201`, duplicate `409`, foreign/missing `404`) |
| DELETE /{incident_id}/evidence/{evidence_id} | Removes attached evidence (`204`) |
| PATCH /{incident_id}/transition | Moves `OPEN` → `INVESTIGATING` / `MITIGATED` / `RESOLVED`, `INVESTIGATING` → `MITIGATED` / `RESOLVED`, `MITIGATED` → `INVESTIGATING` / `RESOLVED`, `RESOLVED` → `reopen` (`OPEN`). Resolving requires a non-empty resolution (`422`) |
| POST /{incident_id}/verify | Marks a `RESOLVED` incident's solution as human-verified (`409` if not resolved, `422` if resolution empty) |

`WS /ws/incidents` uses the stream ticket protocol with channel `incidents` and sequence cursor `incident_events.id`.

## Assistant

`POST /api/v1/assistant/query` requires an authenticated browser session, trusted Origin, `X-LogMind-Request: 1`, and JSON. No database migration or external provider is required.

Request fields: `question` (2–500 chars), optional `application_id` (foreign IDs return `404`), `consent` (must be `true`, else `422`), `mode` (`"offline"` default or `"external"`), `allow_fallback` (default `true`), and `limit` (1–10, default `6`).

When `mode="external"` and no external AI provider is configured, `allow_fallback=false` returns `503`, while `allow_fallback=true` returns `200` with `mode="offline_fallback"`, `provider_status="unavailable"`, a warning banner, and local TF-IDF citations. Responses include numbered citations (`C1`, `C2`, …) with `kind`, `ref_id`, `application_id`, `title`, redacted `snippet`, `timestamp`, `score`, `verified`, `flagged` (true when instruction-like text is detected), and source `url`.

## Reports

All routes live under `/api/v1/reports` and require an authenticated browser session. Schedule mutations require Developer or Admin role, trusted Origin, `X-LogMind-Request: 1`, and JSON.

| Method and path | Purpose |
|---|---|
| GET /preview | Live JSON report snapshot (`application_id`, `period=daily\|weekly\|monthly`, or `start`/`end` inclusive IST dates up to 366 days) |
| GET /export | Attachment download (`format=pdf\|json\|csv`, same scope/date filters, `X-Content-Type-Options: nosniff`) |
| GET /schedules/{id}/latest | Downloads the latest saved snapshot in the configured format. Returns 404 for other owners or missing snapshots. |
| GET /schedules | Lists up to 50 schedules owned by the current user |
| POST /schedules | Creates a schedule (`201`, unique name per user `409`, foreign app `404`, limit 50) |
| PATCH /schedules/{id} | Updates name, app scope, period, format, or `enabled` and recomputes `next_run_at` |
| DELETE /schedules/{id} | Removes an owned schedule (`204`) |
| POST /schedules/{id}/run | Generates the period report, updates `last_run_at`, advances `next_run_at`, and records an audit event |

PDF exports are generated in pure Python (`%PDF-1.4`, Helvetica Type1 fonts). CSV exports neutralize leading formula characters (`=`, `+`, `-`, `@`, `\t`, `\r`).

Revision 0010 adds nullable `snapshot_at` to schedule metadata. Enabled schedules for active developers and admins run locally at the next IST midnight, Monday or first day of the month. The API checks every 30 seconds. During catch-up only the last completed calendar period is retained. Manual runs use the rolling preview range and replace the snapshot even when automatic execution is disabled. Changing scope or period invalidates the stored snapshot. Verified solutions count currently verified incidents whose verification timestamp falls inside the selected period. Open counts reflect the state at generation time.

## Hybrid decisions

New training responses add `evaluation.hybrid` alongside `forest` and `baseline`. All three use the same held-out minutes. Without complete labels they report flag counts only. The anomaly field `anomaly_score` remains the raw forest score. `evidence_json.threshold` is its training cutoff. Compare these only to interpret the forest component. A range alert can fire below that cutoff.

- `range_deviation` identifies a value outside its training range and more than three population standard deviations from its training mean. A changed constant feature qualifies. Missing or never-observed values are excluded.
- `corroborated_forest` requires a forest score above its training cutoff and deviations over two standard deviations in at least two distinct signal groups. Error counts, critical counts, error rate and unique errors count as one group. Mean and p95 latency share another. Log count and request rate share another.
- `isolation_forest` remains the trigger for legacy artifacts. Retraining creates a new version without changing historical findings.

The first qualifying range signal takes precedence. New evidence includes `trigger` and up to four deviations. The public `anomaly_type` carries the same trigger.
