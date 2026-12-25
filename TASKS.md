# Work queue

- [x] 0 Inventory workspace and tools. Set decision log, milestones and acceptance gates.
- [x] 1 Initialize React and FastAPI, SQLite, Alembic, proxies, scripts, responsive health interface and automated checks.
- [x] 2 Add ORM mappings and migration for users, sessions and audit events. Include uniqueness and expiry tests.
- [x] 2 Derive Argon2id hashes, issue opaque server sessions, apply rate and CSRF controls, handle expiration and password changes.
- [x] 2 Implement registration, login, logout, current user, password change and protected routes. Test role enforcement and isolation.
- [x] 3 Implement owner-scoped applications and services, hashed API key lifecycle, heartbeats and management UI. Test two-user access and role restrictions.
- [x] 4 Add single and bulk ingestion using active application keys. Test validation, redaction, normalization, deduplication, durable commits, bounded queue and recovery after restart.
- [x] 5 Build Log Explorer with FTS5 synchronization and fallback, filters, sorting, cursor pagination, saved filters, safe highlighting, trace correlation and JSON/CSV exports.
- [x] 6 Build authenticated application-scoped WebSocket streaming with origin checks, bounded buffers, reconnect and recovery, then verify Live Logs controls and slow-client cleanup.
- [x] 7 Dashboard and analytics with owner-scoped history, latency, health, charts and restart reconciliation.
- [x] 8 Implement the DSA engine with hash maps, min-heap Top-K ranking and sliding windows.
- [x] 9 Build the Python SDK and verify local installation and integration with the API.
- [x] 10 Build and test the alert system with user-owned rules and real evaluations.
- [x] 11 Build the training and evaluation pipeline, anomaly detection and ML dashboard. Connect verified anomaly results to alerts.
- [x] 12 Trace scoped evidence (logs, alerts, anomalies) through incident lifecycle to resolution and a human-verified solution, with live `/ws/incidents` updates.
- [x] 13 Retrieve scoped TF-IDF matches and cite evidence. Test offline, provider failure, consent and adversarial text.
- [ ] 14–17 Follow the [implementation plan](IMPLEMENTATION_PLAN.md) in sequence and keep the phase reports current.
- [ ] 18 Optional distributed work requires stable local acceptance.
