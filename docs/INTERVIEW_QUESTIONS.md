# Interview practice

## Phase 0

**Why choose a modular monolith?** I can trace a request through typed modules without deploying extra services on an 8 GB laptop. I would split out workers when measured contention justified it.

**Where is the main scaling limit?** SQLite serializes writers. Measure write latency under load before adding a broker or moving storage to PostgreSQL.

## Phase 1

**How did you prove the UI uses the backend?** The browser test compares the rendered revision with the real readiness endpoint and checks that manual refresh adds two results. A separate test feeds the client HTML and verifies it reports a failure.

**What happens after a failed migration?** The HTTP server may respond to liveness while readiness returns 503. Startup checks readiness before announcing success.

**Why use a proxy?** Relative browser requests keep a single origin during development. A missing route that falls back to HTML must never count as a healthy JSON response.

**How would you explain the demo?** Show the request path, run a check, compare the two timestamps across a restart and explain which state is stored in SQLite and which state belongs only to the tab.

## Phase 2

**Why store sessions in SQLite?** Account changes can revoke active sessions immediately. The cost is an indexed read on every protected request. A self-contained signed token would require additional revocation logic.

**Why two different hash algorithms?** Passwords are user-chosen and use a memory-hard password hasher. Session identifiers are generated from random bytes and use a fast digest for database lookup.

**How do you prevent privilege escalation?** Registration rejects extra fields, assigns the Developer role on the server and separates local operator actions. The server checks current permissions before returning protected records.

## Phase 3

**How do you handle two simultaneous rotations?** A conditional update claims the active row in a transaction. Only the transaction that revokes it can insert the replacement. The concurrency test expects one success and one rejection.

**How do you avoid cross-user access?** Look up the application by both owner and ID, then constrain child queries to its ID. Heartbeats derive the application from the API key. Even an Admin has no global ownership bypass.

**Why use heartbeats?** An idle application can be healthy without emitting logs. Explicit signals measure recent contact, with a stale state for uncertain availability.

## Phase 4

**Can the queue lose a successful request?** The database commits the log and its processing marker first. The queue only asks the worker to check the table. Startup scans that table even if the process stopped before notifying the worker.

**What guarantees does the receipt provide?** It confirms a committed insertion or duplicate. Clients retain event IDs through retries. It does not guarantee exactly-once network delivery or that background processing has already finished.

**How do you keep one slow worker from exhausting memory?** Limit request size and in-flight requests, batch database work and reject fresh submissions beyond the pending budget with 503 and Retry-After. A full queue of wake-ups does not require storing another copy of the event.

## Phase 5

**Why synchronize the search index with triggers?** Inserting or deleting a log updates the FTS index in the same transaction. A queue-based indexer would introduce a period when committed logs might be absent from search.

**How does cursor pagination handle ties?** The selected column and unique ID form a stable ordering. Pages continue strictly past the last pair and exclude arrivals after the initial ID ceiling. Missing latency and HTTP values sort below valid numbers.

**How do exports avoid memory spikes?** The API iterates the database stream in small batches and serializes one record at a time. The browser downloads the response as a file. A slow download still occupies a connection.

**Can a saved search override authorization?** No. Saved criteria are validated again as query parameters, and every query independently checks the authenticated owner.

## Phase 6 · Streaming

- Why can repeated notifications collapse into a single flag? The stored rows carry the data. The flag tells the reader to check the database again.
- How do you avoid missing a commit during recovery? Take a fixed upper bound for HTTP replay and start the socket immediately after that ID.
- Why release the database connection before sending? Waiting on a slow browser while holding a connection could block other requests in a small pool.
- What does Clear remove? It empties the display array. The cursor and stored rows remain intact.

## Phase 7 · Dashboard

- Why use event time? It places delayed logs in the period when the event actually occurred.
- Why show a dash for missing latency? A missing measurement is different from a measured zero.
- How do you verify a percentile? Sort a known sequence and check the value at ceil(0.95 × N), using one-based ranks. For 0 through 999 the answer is 949.
- How do you know if an application is active? Check the most recent explicit heartbeat. A quiet application can still be healthy.
- What prevents cross-account comparisons? The server applies an owner-scoped application query to every aggregate, including the previous period.

## Phase 8 · Ranking

- Why use a min heap for the largest K? The weakest retained winner is immediately available for replacement.
- Why compute ranks after expiration? Subtraction can change the order. Rebuilding from the active map avoids stale heap entries.
- Why use event timestamps? A delayed log should contribute to the period where the event happened. Sorting the snapshot allows the deque to expire events in order.
- How do you test ties? Shuffle input, compare with a full sort by negative score and ascending key, and repeat at different K values.
- What if K exceeds the number of groups? Return every qualifying group once. Empty inputs return an empty list.
- What does a high mean with a single sample tell you? Only that one measured call was slow. Check the sample count and the broader latency distribution.

## Phase 9 · SDK

- What happens when the API is unreachable? The sender retries transient failures within a budget and updates failure counters. The caller can continue.
- How does the client avoid logging itself? Thread-local recursion guards suppress forwarding while sending or handling an existing record. The SDK does not emit its delivery failures through Python logging.
- Why collect route templates? Requests for /items/42 and /items/43 belong to one /items/{item_id} group. The template avoids forwarding the raw IDs and query parameters.
- Why can a successful flush coexist with a failure counter? A flush waits until earlier messages have finished processing. Some may have exhausted their retries.
- How can a daemon worker lose data? A crash or forced shutdown can discard in-memory work. Use the context manager or close explicitly.

## Phase 10 · Alerting

- How does acknowledgement differ from recovery? Acknowledgement records human attention. Recovery requires evidence that the condition cleared.
- What keeps a restart from duplicating notifications? The rule, active episode and event history persist in SQLite. A partial unique index prevents two active rows for one rule.
- Why require samples across a sustained CPU window? One high reading cannot establish five minutes of pressure. The monitor checks coverage and gaps.
- What happens if the browser disconnects? The transition commits first. Reopening Notifications reads the stored history. Socket clients can replay by sequence ID.
- Why can a quiet application remain connected? Only explicit heartbeats measure its presence. Log frequency depends on workload.

## Phase 11 · Machine learning

- Why export Isolation Forest trees to JSON instead of saving a joblib/pickle file? It removes deserialization risk and avoids importing scikit-learn/numpy inside the API process, keeping memory low.
- How do you guarantee exported trees produce identical scores? Pack feature inputs to IEEE 754 `float32` to match scikit-learn's internal split dtype and assert `max_export_error <= 1e-10` during training.
- Why use a chronological 80/20 split instead of a random split? Random splits leak future conditions into training and overestimate detection quality on time-ordered logs.
- Why compare against a 3σ baseline? On synthetic step changes a simple statistical baseline can outperform Isolation Forest; benchmarking honestly prevents assuming ML is always better.
- How do anomaly detections trigger alerts without tight coupling? The detector writes `anomalies` rows and the existing alert monitor evaluates `anomaly_count` on `detected_at`, reusing cooldowns, lifecycle and WebSocket notifications.

## Phase 12 · Incidents

- Why snapshot evidence at attach time instead of only storing foreign keys? Snapshots preserve redacted context even if source logs are rotated or alerts change state later.
- What stops a user from linking another tenant's log ID as evidence? `resolve_evidence()` queries by both `ref_id` and `incident.application_id` after verifying ownership of the incident, returning `404` for mismatches.
- Why invalidate `solution_verified` when editing `resolution` or reopening? So a previous human sign-off never silently applies to an altered or disproven fix.
- How does `/ws/incidents` stay resilient across disconnects? It reuses the ticketed single-use auth handshake and streams committed `incident_events` strictly past the client's `after_id` cursor.

## Phase 13 · Assistant

- Why use TF-IDF before an external LLM? It runs offline in milliseconds with zero paid API dependency, low memory, deterministic ranking, and direct evidence citations.
- How do you defend against prompt injection hidden inside application logs? Treat all retrieved text as untrusted data, strip control characters, redact secrets, flag instruction-like patterns with warnings, and render everything as plain text.
- Why require explicit consent on every query? It makes telemetry access transparent and ensures users consciously opt in before searching across sensitive logs and incidents.
- How do you verify provider-failure behavior without calling a paid API? `mode="external"` simulates an unavailable provider, returning `503` when `allow_fallback=false` and `offline_fallback` with cited local matches when `allow_fallback=true`.

## Phase 14 · Reports

- Why emit pure-Python PDF 1.4 instead of installing WeasyPrint or ReportLab? It keeps the local footprint lean with zero native library dependencies while still producing standards-compliant downloadable PDFs.
- How do you protect spreadsheet users when exporting error messages as CSV? Prefix values starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with an apostrophe to prevent formula execution.
- How are weekly and monthly schedules calculated without timezone drift? Convert current UTC to IST (`+05:30`), find the next Monday or 1st of the month at 00:00 IST, and store that boundary back as UTC.
