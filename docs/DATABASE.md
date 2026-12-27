# Database

Alembic tracks version_num in alembic_version. Revision 0001 creates installation with an integer primary key restricted to 1 and a UTC created_at timestamp defaulted by SQLite. That single row lets a restart check distinguish an existing installation from a newly initialized file. Revision 0001 contains no user data or relationships.

Each connection sets foreign_keys ON, journal_mode WAL and a busy timeout (default 3000 ms). A writer still serializes other writes. Readiness checks the effective settings. A failed migration must be investigated before further use.

From backend, use the project interpreter to run `python -m alembic current` or `python -m alembic upgrade head`. Create reviewed revisions with `python -m alembic revision -m "description"`. Migrations are online and explicit. Account ORM mappings live in backend/app/models/auth.py. Test upgrades on disposable copies before touching valued data.

For an offline snapshot stop all processes using the file, copy the entire data directory including any WAL sidecars into a separate private folder and preserve the original. Test a copy using LOGMIND_DATA_DIR before relying on it. Automated backup and restore are future work.

## Revision 0002

The installation row remains intact. Users have unique lowercased emails, Argon2id hashes, active flags, checked roles and UTC timestamps. Sessions use a digest primary key and indexes on owner and expiration. Audit events index the account ID and retain action and metadata. Deletes cascade to sessions and set audit user IDs to null. Downgrading to 0001 drops account data. Use disposable databases for downgrade tests.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : owns
    USERS o|--o{ AUDIT_LOGS : concerns
    USERS {
        int id PK
        string email UK
        string role
    }
    SESSIONS {
        string token_hash PK
        int user_id FK
        datetime expires_at
    }
    AUDIT_LOGS {
        int id PK
        int user_id FK
        string action
    }
```

## Revision 0003

```mermaid
erDiagram
    USERS ||--o{ APPLICATIONS : owns
    APPLICATIONS ||--o{ SERVICES : contains
    APPLICATIONS ||--o{ API_KEYS : authorizes
```

The unique tuples are (owner_id, name, environment) for applications and (application_id, service_name) for services. Names are trimmed and case-sensitive. API key digests have a unique index and application_id has a separate index for listing. IDs use SQLite AUTOINCREMENT to avoid recycling deleted registry IDs. Deleting an application cascades to its services and keys. Downgrading removes the three registry tables.

Status is computed from last_seen_at at read time. This avoids a background writer and outdated persisted flags. Connection timestamps change only on explicit accepted heartbeats. Key use and application and service timestamps commit together. The optional named service must already belong to the authorized application.

## Revision 0004

The logs table uses an increasing integer ID and a unique (application_id, event_id) constraint. Indexes support arrival order, event-time ranges, service references and fingerprint grouping. Event timestamps and server receipt times are distinct UTC values. A deleted service sets service_id to null and keeps the captured service name. Deleting an application cascades to its logs. Downgrading this revision removes all logs and pending work.

```mermaid
erDiagram
    APPLICATIONS ||--o{ LOGS : owns
    SERVICES o|--o{ LOGS : emitted
    LOGS ||--o| PENDING_LOGS : awaits
```

The pending_logs table contains only a unique foreign key to logs.id. The writer commits both rows together. A worker updates normalized_message and fingerprint and removes each matching marker in the same transaction. A crash cannot leave a committed acknowledgment dependent solely on memory. Startup runs a bounded scan of pending markers. Foreign-key cascade also removes markers for deleted logs.

## Revision 0005

saved_filters ties a validated criteria object and unique name to a user. An optional application foreign key removes application-specific views when the application is deleted. New composite indexes cover application-scoped correlation, level, environment, service, HTTP status and latency.

When SQLite exposes FTS5, the migration creates an external-content virtual table named log_messages, keyed by logs.id. It rebuilds from existing messages, then insert, message-update and delete triggers keep the index transactionally synchronized. Background updates to fingerprint and normalized_message leave the message index untouched. Cascaded log deletion also fires the delete trigger. The index stores searchable tokens, and the sanitized source remains in logs.message.

When FTS5 is missing at migration time, the migration omits the virtual table and triggers. Search checks both module and table availability and reports engine=like. The fallback uses escaped case-insensitive substring matching, intended for small local databases. FTS5 matches word prefixes instead. SQLite LIKE has more limited Unicode case handling. Keep the same SQLite capabilities when moving an indexed database. A runtime lacking FTS5 cannot maintain existing FTS triggers. Enabling the module later on a fallback installation requires a reviewed index creation and rebuild migration.

## Phase 7

Analytics reuses revision 0005. The application and timestamp index supports event range filters. The fingerprint, service ID and response time indexes support grouping and selection. SQLite can still require temporary sorting for percentile and grouped results. No secondary analytics store is maintained.

## Phase 10 · Alerts

Revision 0006 adds alert_rules, alerts and alert_events. Rule names are unique within an application. The rule stores the last trigger time and whether the condition has cleared. A partial unique index permits only one unresolved alert per rule. Immutable transition records have increasing IDs and indexes for application and episode history. Application deletion cascades to all three tables. Downgrading to 0005 removes this history.

## Phase 11 · Machine learning

Revision 0007 adds `ml_models` and `anomalies`. `ml_models` stores per-application model versions, evaluation metrics JSON, a deferred data-only tree JSON artifact, scoring cursor, scored-window count and last score, indexed by `(application_id, id)`. `anomalies` stores detected unusual one-minute windows with a unique `(application_id, window_start)` constraint, `(application_id, detected_at)` index, score, severity, description, evidence JSON, optional `service_id` (`SET NULL`) and foreign key to `ml_models` (`CASCADE`). Application deletion cascades to both tables. Downgrading to 0006 removes model versions and anomaly findings.

## Phase 12 · Incidents

Revision 0008 adds `incidents`, `incident_evidence`, and `incident_events`. `incidents` tracks status, severity, redacted root cause/resolution, `solution_verified`, verifier/creator user references (`SET NULL`), and timestamps, indexed by `(application_id, id)` and `(application_id, status)`. `incident_evidence` stores point-in-time redacted JSON snapshots keyed by a unique `(incident_id, kind, ref_id)` constraint. `incident_events` stores immutable lifecycle events indexed by `(application_id, id)` and `(incident_id, id)` for timeline display and `/ws/incidents` cursor streaming. Application deletion cascades to all three tables.

## Phase 14 · Reports

Revision 0009 adds `report_schedules` keyed by `owner_id` (`CASCADE`) and optional `application_id` (`CASCADE`), storing `name` (unique per owner), `period` (`daily`, `weekly`, `monthly`), `format` (`pdf`, `json`, `csv`), `enabled`, `last_run_at`, and IST-aligned UTC `next_run_at`, indexed by `(owner_id, id)`. Downgrading to 0008 drops scheduled report definitions.

## Revision 0010

Each schedule keeps one deferred JSON snapshot and its UTC generation time. The scheduler finds due rows using the enabled and next-run index. Changing application or period clears the snapshot. Deleting an application removes its schedules and clears the owner's all-application snapshots. Downgrading to 0009 removes stored snapshots and preserves schedule definitions. See [backup and recovery](../README.md#backup-and-recovery) before migrating.
