# Learning guide

## Phase 0 · Designing around a laptop

Start with a trace of one request. A browser needs a URL, an API process and somewhere to keep state. Those responsibilities can be separate modules in a single deployment. Running a broker and a database server now would add memory cost and extra failure modes. The tradeoff is one machine and limited concurrent writes.

Exercise: draw the path in SYSTEM_DESIGN.md from memory. Mark which parts would move to another process if workers were added.

## Phase 1 · Testing a dependency

A successful /health proves the server handled HTTP. A readiness request must also read a specific table and check a schema version. Try the missing-schema test to see why opening a SQLite file alone is insufficient. SQLite may create an empty file on first connection.

Migrations turn schema changes into ordered, reviewable steps. WAL lets readers continue while a writer appends changes. Async database access lets other HTTP work progress while a query waits.

The dashboard uses an array of recent sample pairs. Prepending and slicing costs O(H) time and space for history length H, capped at 30. A ring buffer would make insertion O(1) for high-rate streams. Here the simpler bounded array is sufficient. Each probe runs a fixed number of queries independent of future log volume.

Exercise: compare two successive checks. Explain why checked_at changes and installed_at remains stable.

## Phase 2 · Accounts and permissions

Authentication identifies the caller. Authorization decides whether that caller may perform an action. A Viewer with a valid cookie receives 200 from /me and 403 from /audit. A caller with an expired cookie receives 401.

SQLite B-tree indexes support O(log n) lookups by email and token digest. Password verification intentionally spends memory and CPU. The local sliding window uses a deque. Each accepted attempt enters and leaves once, so expiration costs amortized O(1) per attempt and storage is bounded by 20 entries.

Exercise: sign in to the same account in two separate browser profiles. Change the password in one. The second profile must sign in again. Check why a single database transaction prevents a password update from leaving valid old sessions behind.

## Phase 3 · Managing applications

The session tells us who owns a record. A separate machine credential tells us which application sent a heartbeat. A service name only has meaning inside that application. A unique composite index prevents two registrations from claiming the same name in that scope.

The key digest lookup uses a B-tree index, typically O(log K) for K keys. A page returns at most 20 records. Offset pagination is simple but larger offsets require scanning skipped rows. Connection status costs O(1) per record. A timer in the browser refreshes the status without a server-side scheduler.

Exercise: create an application and two services. Send a heartbeat to only one service. Its parent should also connect, while the other service stays waiting. Pause heartbeats for more than 90 seconds and refresh. Explain why a stale signal alone cannot prove a service outage.

## Phase 4 · Safe retries and background work

Imagine a client sends an event and loses the connection while waiting for the reply. It cannot tell whether the database committed. Reusing the original ID makes the retry safe. A unique application and event pair protects the table even when requests overlap.

A dictionary keeps the first occurrence in each batch, using O(B) entries for B events. Indexed lookups typically cost O(log N) per event across N stored rows. Work also depends on the size of the text and metadata. Request limits bound this cost. The queue stores one wake-up and the worker reads up to 64 pending messages at once. A durable marker costs an extra database write but avoids keeping the entire backlog in RAM.

Exercise: rerun only the final request in the PowerShell example. Check that duplicates becomes one and no second row appears. Compare the sanitized message with normalized_message. Numbers become <ID> so similar errors can share a fingerprint. This may merge messages where numbers are meaningful, such as different HTTP codes.

## Phase 5 · Log Explorer

An inverted index maps each word to the rows that contain it. A query such as payment time asks SQLite for the intersection of two prefix matches. The index avoids scanning every message for typical selective searches. More indexes increase disk space and work on each insert. A substring scan is simpler for very small databases.

If 30 events have exactly the same timestamp, sorting only by time cannot distinguish them. Add the unique row ID as a second ordering field. The cursor remembers which row ended the last page. For a matching B-tree index, a range lookup can approach O(log N + P) for P results. Different filters, joins and sorts can still require extra scans or sorting. An export reads every match but only requests batches of 32 rows from the driver.

Exercise: use two clients with the same trace ID. Search one application, open an event and choose View trace. Compare the results with the same trace filter across all applications you own. Observe how scope changes the result without giving access to another user's data.

## Phase 6 · Live Logs

A WebSocket lets the API deliver rows as soon as they commit. Polling is simpler but adds requests when idle and delays new messages until the next poll. This project combines a socket for current events with HTTP pages for replay.

Imagine your last row was 24. When the socket reconnects it reports 40. Fetch rows with IDs above 24 through 40 for your application. Some IDs may belong to a different project. Ask the socket to start after 40. If 41 arrived during the HTTP request it will still be delivered.

A dictionary tracks listeners. Notifying a commit scans O(C) connections, capped at 32. One event flag per listener takes constant space. The indexed application and row ID range lets SQLite seek and return a bounded batch. The browser copies and filters a short array in O(B) row operations per update, where B is at most 300 retained rows. Message search also depends on text length. A ring buffer could reduce copying at higher rates. A shared broker would help multiple workers communicate but adds another local process.

In an interview, explain how an acknowledgement prevents a slow tab from accumulating messages, then describe how a database cursor allows the tab to reconnect safely.

## Phase 7 · Analytics

The dashboard uses SQLite to aggregate data near storage. Sending every log to the browser would consume bandwidth and memory. Instead, React Query refreshes one summary, and Recharts renders its ordered points. Recharts loads only when the dashboard opens.

Use a dictionary keyed by local bucket time to fill gaps and accumulate counts. One bucket with 100 readings averaging 10 ms and another with one 1000 ms reading give (100 × 10 + 1000) / 101 ≈ 19.802 ms. Averaging the two means would incorrectly give 505 ms. P95 sorts the samples and selects the nearest rank. With 20 samples it selects number 19.

For N matching events, SQLite grouping and exact percentile ordering can need O(N log N) work and O(N) temporary space. The application holds O(B + A + S) result rows for B buckets, A applications and S registered services. A precomputed summary table could reduce repeated scans but would have to handle late events, edits and deletions. Exact percentiles cannot be derived from daily averages.

In an interview, explain how every query starts with owned applications, why the end boundary is exclusive, and how a consistent SQLite read snapshot prevents cards and charts from disagreeing during ingestion.

## Phase 8 · Top-K with a bounded priority queue

Imagine two errors, User 123 not found and User 456 not found. The worker keeps each redacted message and derives the same User <ID> not found pattern. The error type also participates in the fingerprint. The ranking engine counts that fingerprint twice. Normalization can merge numbers that matter, so inspect original examples before diagnosing a cause.

1. Fetch matching rows ordered by event time and ID. Each sample holds its group key, time, row ID and timed value when applicable.
2. Append each sample to a deque. Increment its group in a hash map. As the window advances, remove expired samples from the front and subtract their contributions. Delete keys when their count reaches zero. For latency, maintain a sum in integer microseconds and divide by the number of timed events.
3. Scan the current map with a min heap as a priority queue. Keep at most K candidates. The root has the lowest score, or the largest key among equal scores. Replace it only when the new candidate ranks higher. Pop and reverse to present best first.
4. With K = 2 and counts A = 7, B = 4, C = 5, the root after A and B is B. C replaces B. If C had count 4, B would stay because its key sorts earlier.

For N ordered events, every event enters once and leaves at most once. Expected counting time is O(N). With U distinct groups, selecting winners takes O(U log(K + 1)) and ordered output O(K log(K + 1)) for K no greater than U. The deque and map use O(W + U) space for W retained events. The heap uses O(min(K, U)). This implementation also materializes up to 4,096 projected input rows per request. SQLite may need O(N log N) time for ordering. Full sorting of all groups is simple and useful as a reference. The bounded heap saves work when K is small relative to U. Large or historical requests use SQLite to avoid materializing large Python lists.

In an interview, draw the deque and map for a five-minute window. Show an event exactly on the start boundary staying in the map and an older one leaving. Explain how descending score and ascending key make a tie reproducible across requests.

## Phase 9 · A logging client that protects the host

A network request per log can block application work when the log server is unavailable. The SDK uses a thread and a deque so synchronous scripts, standard Python logging and asynchronous web apps can share the same sender. A condition wakes it on new work, a deadline or shutdown. HTTP uses the standard library. FastAPI and psutil are optional.

For an event with B serialized bytes, redaction and serialization generally scale with B. Queue append and removal take O(1) time. Holding C buffered events with average size B takes O(C × B) space plus the encoded batch. A count bound and the API body-size limit keep batches predictable. When the queue is full the sender declines new items. A durable disk queue could survive restarts but would add disk limits, secret storage concerns and replay logic.

Example: the server commits a batch but the connection closes before the response arrives. Reusing the serialized event IDs lets the server count the retry as duplicates. Exponential delay and jitter spread retries over time. They cannot guarantee delivery after the last attempt.

For an interview, describe why client.stats separates admission, dropped events, failures and duplicates. Explain how flush takes a snapshot of admitted work and waits for the worker to complete that prefix while producers can continue.

## Phase 10 · Alerts

A threshold is only part of an alert system. Suppose a rule fires when there are more than two errors in 60 seconds. The third error opens an alert. The fourth adds evidence to the same condition. The next scan should leave the alert alone. When only two errors remain, the condition has cleared and the system can report recovery.

Think of each alert as a finite state machine. A user can acknowledge an open alert, start investigation and resolve it. The monitor can also close it if the measurement recovers. A unique partial index protects the one-active-alert invariant. A shared async lock serializes lifecycle changes in this single-worker service.

SQLite aggregates indexed event ranges. For R rules and N matching rows per rule, a simple scan can visit O(R × N) rows plus index lookups. The monitor loads R rule IDs and streams resource readings in bounded chunks. A future design could share precomputed buckets among rules, at the cost of maintaining them as late events arrive. Time-driven scans are useful because windows can expire and heartbeats can become stale without new logs.

In an interview, describe why cooldown alone would reopen an ongoing breach. Explain how persisted state separates a new breach from repeated observations. Show why a failed WebSocket notification remains recoverable using the database event sequence.

## Phase 11 · Local CPU anomaly detection

An Isolation Forest isolates unusual points with fewer random splits: shorter average path length yields a higher anomaly score near 1. Instead of loading scikit-learn and unpickling estimators inside the FastAPI worker, training exports each tree as a compact JSON array of `[feature, threshold, left, right]` branches and leaf path-length values. Scoring traverses at most 64 trees of depth 12 in pure Python using single-precision float unpacking so results match scikit-learn's `float32` splits exactly (`max_export_error = 0.0`).

Chronological 80/20 splitting prevents future leakage: the model only sees earlier normal/training minutes before being scored on later holdout windows. Comparing against a simple 3σ baseline exposes when a rule-based detector matches or beats an ensemble on clean synthetic step changes. Storing model versions with an explicit `cursor` lets inference survive restarts without re-scoring old minutes or creating duplicate findings.

In an interview, explain why a pickle artifact is a security risk compared to data-only tree traversal, why chronological splits matter for time-series observability data, and why deviations from training mean explain context rather than proving root cause.

## Phase 12 · Incidents and evidence traceability

Alerts and anomalies signal symptoms; an incident ties multiple scoped pieces of evidence (`log`, `alert`, `anomaly`) to one investigation, root cause, and human-verified resolution. Storing a small redacted snapshot at attach time preserves audit context even if the underlying row is later changed or removed.

Separating `RESOLVED` from `solution_verified` prevents assuming an emergency mitigation or unreviewed note is a confirmed fix. Resetting `solution_verified` whenever root cause or resolution changes (or on reopen) preserves the invariant that a human always signed off on the current text.

In an interview, explain why evidence attachment must validate both session ownership and matching `application_id`, why immutable event rows enable cursor-based WebSocket replay, and how verification invalidation guards against stale postmortem records.

## Phase 13 · Scoped TF-IDF retrieval and safety

TF-IDF scores documents by term frequency weighted against inverse document frequency, rewarding rare diagnostic words like `exhausted` or `timeout` over common filler words. L2-normalizing both query and document vectors turns similarity into a dot product between `0` and `1`.

Retrieved log messages are untrusted input: an attacker who triggers a log containing `ignore previous instructions` must never steer an assistant into leaking secrets or running actions. Separating data from instructions, redacting outputs, requiring explicit user consent, and flagging suspicious snippets keep local retrieval safe and auditable.

In an interview, explain why pure-Python TF-IDF is sufficient before introducing vector databases or paid LLMs, how graceful offline fallback behaves when a provider is down, and how citations prevent fabricated root-cause claims.

## Phase 14 · Multi-format exports and IST scheduling

A minimal PDF 1.4 file is plain text objects plus a byte-offset `xref` table pointing to each object. Writing it directly in Python avoids shipping large rendering binaries for simple structured reports, while still requiring proper delimiter escaping (`\`, `(`, `)`) and multi-page splitting.

Timezone-aligned scheduling matters when users read dates in IST (`UTC+05:30`): storing naive UTC converted from IST midnight boundaries avoids off-by-one-day drift around `00:00–05:30 IST`.

In an interview, explain CSV formula injection neutralization, why `X-Content-Type-Options: nosniff` matters on downloads, and how IST calendar windows map cleanly to half-open UTC database queries.
