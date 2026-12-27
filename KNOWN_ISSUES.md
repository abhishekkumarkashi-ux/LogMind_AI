# Known limitations

- Local account, application and service management with heartbeat monitoring and structured log ingestion. Keep the servers on loopback HTTP. Email ownership, recovery, distributed throttling and external deployment are unverified or unavailable. See [account security](docs/SECURITY.md).
- Live Logs follows one application per view. Reloading starts with its newest 50 rows. Pause and reconnect keep the cursor in memory. Only the newest 300 rows remain visible. Use Explorer for older records.
- Heartbeat status reflects recent contact only. A missing signal does not establish an outage. The local limiter allows 600 heartbeat attempts per minute shared across clients. SDK heartbeats share this limit.
- Registry lists use 20-row offset pages. Concurrent insertions may shift items between pages. Service names must match the registered spelling. Deleting an application permanently removes its services, credentials and logs.
- Setup assumes Windows PowerShell, Python 3.12 for the API, Python 3.13 for ML and Node 22.13+ on the 22 line or Node 24. The exercised Node version is 24. Edge is required for the optional browser suite.
- The status history is per page, limited to 30 pairs and reset on reload. Mobile tables scroll horizontally.
- Stop verifies PID, creation time, executable, command line and workspace. Vite terminates directly. The API is signaled to drain. Pending log work survives restart. Avoid running multiple checkouts against the same local database.
- The OneDrive path guard detects conventional names. Custom synchronization folders require manual care. The measurement script assumes default database storage.
- Redaction is pattern-based. Filter sensitive data at the source. The recent panel polls ten events. Derived fields may briefly be null. No automatic log retention or disk quota is configured yet. Monitor free space and database growth.
- Log Explorer searches message words. If FTS5 is unavailable during migration, a slower LIKE fallback handles small databases. Saved filters hold up to 50 private criteria sets per user. Query terms travel in URLs. Avoid secrets in searches.
- Cursor pages exclude newer arrivals but can change after deletion or background enrichment. Rerun a search if the cursor row has been deleted. Downloads evaluate current matches and hold a database connection while streaming. Avoid running multiple large exports on the two-connection local pool.
- Only the [specific local loads](LOAD_TEST_RESULTS.md) were verified. Recovery under corruption and production deployment remain unverified. Fresh schema and repeat setup were tested locally. A separate clean Windows machine was not tested.

- Stream tickets and wakeups require the single API worker. Metrics count newly delivered rows. Incident sockets deliver scoped timeline events. No long-running load or multi-worker test has been performed.

- The dashboard refreshes every 15 seconds while visible. Health is current even when viewing old dates. Today's counts may cover only part of the day. Top errors can lag behind ingestion until fingerprints are ready. Exact percentile sorting and full application and service inventories can cost more on large datasets. Anomaly and incident statistics await their respective producers.

- Ranking windows refresh from SQLite every 15 seconds in the foreground. Only completed fingerprints qualify for error groups. Service names reflect stored snapshots. Endpoint ranking needs an explicit path template in metadata.endpoint plus response_time_ms. Raw path IDs can split a logical route into distinct groups. SQL aggregation for large histories still incurs database scan and grouping costs.

- The SDK defaults to an in-memory buffer. The [optional disk spool](sdk/python/README.md#optional-crash-recovery) recovers queued logs on restart. A full spool drops new events. Failed deliveries need monitoring and replay. Inspect client.stats and close explicitly. Redaction is pattern-based. Sampled system measurements are INFO logs and affect log counts. An application service must already be registered. The client is local-install only.

- Alerts use a single local worker, with a three-second wait between passes and up to 50 rules per application. Short conditions between scans may be missed. Resource samples need SDK metadata and at most 90 seconds between readings. The global toast shows the latest change and may combine rapid updates. Notifications retains every transition. External delivery is off.

- Machine learning requires a separate Python 3.13 `ml-venv` (`scripts/setup-ml.ps1`). Only complete, nonempty one-minute windows (60 minimum, 1,440 maximum, up to 50,000 events) in the last 30 days are used. Synthetic benchmarks cannot be mixed with live data or other synthetic dataset IDs and do not estimate production accuracy. Uncalibrated Isolation Forest scores and feature deviations are investigation context, not proof of root cause. On simple synthetic step changes, the 3σ baseline can outperform the Isolation Forest. Training is serialized to one run at a time in the single API worker. Inference scans every 15 seconds and stops past any minute with unresolved error fingerprints.

- Incidents require an authenticated application owner; evidence references (`log`, `alert`, `anomaly`) must belong to the same application. Evidence snapshots are captured at attachment time (truncated to 300 characters) and do not automatically update if source rows are later modified or deleted. Incident timelines display the newest 100 events per detail view. Automatic incident creation is not configured yet.

- The local assistant uses pure-Python lexical TF-IDF over bounded recent slices (up to 400 logs, 100 alerts, 100 anomalies, 100 incidents) with no external LLM provider configured. It cannot answer semantic paraphrases lacking shared keywords, and adversarial-text checks are pattern-based (all snippets are still rendered safely as plain React text). External mode intentionally returns `503` when `allow_fallback=false` or `offline_fallback` with citations when `allow_fallback=true`.

- Automatic reports require a running API and an active writer account. Only the latest snapshot is retained. The PDF uses WinAnsi Helvetica and represents unsupported glyphs with explicit Unicode escapes. Use JSON or CSV for original Unicode text. Custom ranges are capped at 366 inclusive IST days.

- Phase 15 load measurements require spare memory. The guard samples between operations and cannot detect every transient peak. The isolated benchmark measures a serial workload on Windows, excluding network overhead and concurrent clients.

- The hybrid decision can flag changes in a previously constant signal. Synthetic episode recall does not establish field accuracy. Earlier trained models use forest-only inference until retraining.
- The optional distributed deployment and independent review remain unverified. System-wide memory pressure can interrupt the multiprocess exercise even when its event rate is reduced. See [current evidence](VALIDATION_REPORT.md).
