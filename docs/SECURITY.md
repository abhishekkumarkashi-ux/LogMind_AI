# Local account security

## Who can do what

Registration always creates a Developer and starts a session. There is no public role field or first-user promotion. Developer, Viewer and Admin can inspect their own profile, change their own password and sign out. Only an Admin can request the latest 50 of their own audit events. Use the account ID from the session for all future ownership queries. Application permissions are described below.

The local operator with filesystem access can assign roles from the repository root. Replace the example email with an existing account and choose admin, developer or viewer.

```powershell
Push-Location backend
try {
    & "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" -m app.manage person@example.org admin
} finally { Pop-Location }
```

The command records the role transition and revokes existing sessions for that account. Local filesystem access remains a trust boundary. Keep the database, backups and Windows account private.

## Credentials and sessions

Passwords accept 15–128 characters on creation and change. The server hashes them with argon2-cffi using Argon2id, 32 MiB, three iterations and one lane. A semaphore allows two hash operations at once. The event loop delegates that CPU work to threads. See [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).

The browser stores a 32-random-byte token in an HttpOnly, SameSite=Strict cookie scoped to /api. Only its SHA-256 digest is stored in SQLite. It expires after 12 hours by default. Change LOGMIND_SESSION_HOURS in backend/.env for newly issued sessions (1–168 hours). Every protected call checks database expiry and active account state. Expired rows are pruned on issuance. Sign-out deletes the current session. Password changes check the old password and invalidate every session of that user in one transaction.

This development installation uses loopback HTTP. Secure is disabled for that reason. For an eventual HTTPS deployment enable LOGMIND_SECURE_COOKIE, review origin and host allowlists, use host isolation and configure TLS before exposing anything. Cookies can be shared between services on the same hostname across different ports. Avoid running untrusted localhost services.

## Browser requests and limits

Auth writes require a trusted Origin, a custom X-LogMind-Request header with value 1 and a known body length up to 8 KiB. No cross-origin permission is granted. See [OWASP CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html). The header is a browser request guard, never an authentication secret.

The one-worker instance allows 20 combined registration, login and password-change attempts per rolling minute. A 429 response asks the caller to wait 60 seconds. Logout remains available. A process restart resets this in-memory window. Multi-worker deployment needs shared rate limits and independent per-client protections.

No email verification or recovery workflow exists. Duplicate registration reports that an account exists. Login uses a generic failure message. Validation errors omit submitted values. Do not include credentials in URLs or screenshots. No independent security audit has been performed.

## Application permissions

Admin and Developer can manage their own applications only. Viewer can read their own metadata including key prefixes and dates. All lookups constrain application ownership before resolving children. App heartbeat credentials stop working if the owner becomes inactive or a Viewer. They can work again after privileges return unless revoked or expired.

An issued key contains 32 random bytes encoded after the lm_ prefix. Only its SHA-256 digest, short identifying prefix and lifecycle metadata are persisted. The one-time response disables caching. Closing the dialog discards its copy. Copying puts the secret on the operating system clipboard. Keep secrets outside source code and Vite settings. Rotate or revoke a lost key. Rotation has no overlap period. For a staged switchover create another key first, update your client and then revoke the old key.

## Log content and machine writes

Application keys permit heartbeat and ingestion calls. A key alone never authorizes reading logs. List and detail reads require an authenticated owner, including when that owner is a Viewer. Do not send secrets in URLs, identifiers or names.

Before storage the server recursively replaces sensitive metadata values and scans text for credential assignments, bearer and basic credentials, LogMind keys, private key blocks, JWT-like tokens and database URI user information. A credential assignment masks the remainder of its line to reduce leaks from quoted or spaced values. This can remove useful context. The rules cannot guarantee detection of arbitrary personal data, transformed secrets, or unlabeled credentials. Remove secrets at the sender as well. The database has no application-level encryption.

Validation replies include bounded field names and error codes without echoing the event. SQLAlchemy hides bound parameters in diagnostics. The browser renders stored content as text. The one-worker development server permits eight ingestion requests in flight and 600 attempts per minute across clients. No public endpoint is exposed for shutdown.

## Search and downloads

The server derives the account from its session and joins logs to owned applications. Saved filters cannot grant access. Sort keys resolve through a fixed map. User text becomes quoted token prefixes in a bound FTS expression. Raw SQL and advanced FTS operators are not accepted. React renders highlighted segments as text. CSV output prefixes potential formula cells. Treat exported logs as private data and avoid automatic formula interpretation in spreadsheet software.

The Windows development server strips query strings from Uvicorn access lines. Search terms still travel in GET URLs and may appear in browser tools or other proxies. Never search for actual credentials. Saved searches persist in plaintext in local SQLite, with a best-effort check for recognizable secret patterns.

## Live connections

The browser exchanges its path-scoped session for a time-limited ticket bound to the application and channel. Only digests remain in the single worker. The server validates the origin before accepting, consumes the ticket once, then checks the active user, session expiry and ownership before reading each batch and after idle heartbeats. Limits include 128 outstanding tickets, 32 sockets and 4 KiB inbound frames. Use only on the configured local origins.

## Analytics boundaries

Analytics requires the same browser session as Log Explorer. SQL restricts every aggregate to owned application IDs. A foreign selection yields 404. The UI renders redacted message examples as text. Each historical request is limited to 366 days.

## Ranking scope

Every candidate query joins the owned application registry before aggregation. Explicit selections are checked separately to reject unavailable IDs. Only winning rows in the same read snapshot supply display labels. Route names are untrusted text. Send route templates without credentials or identifiers. Rankings omit paths containing query strings and fragments.

## SDK boundary

Use a dedicated application key in the client environment. The SDK sends it in the X-API-Key header to an explicit origin. It uses normal HTTPS certificate checks, restricts plaintext HTTP to local loopback names, and does not follow redirects. Never distribute this key to browser code. The Python client redacts structured secret keys and common credential patterns before buffering. The server separately applies its own filters. Inspect exception text for confidential content at the source. Install middleware on the monitored app only.

## Alert permissions

Reading history and notifications requires an authenticated application owner. Viewer accounts cannot modify rules or transition alerts. Writes use the existing origin and request-header controls and produce audit records. Socket grants remain tied to one application and session. Rule names appear in the interface and history, so exclude confidential data. Only in-app and dashboard delivery are active. No email, chat provider or webhook is contacted.

## Machine learning boundaries

Model status, evaluation history and anomaly findings require an authenticated application owner. Training requires Developer or Admin role, trusted Origin and `X-LogMind-Request: 1`, and writes an audit record. Model tree artifacts are deferred and never returned by API responses. Inference traverses data-only JSON trees with bounded depth and tree count instead of unpickling scikit-learn estimators, eliminating arbitrary-code deserialization risk. Synthetic dataset metadata (`logmind_dataset`, `logmind_truth`) cannot be mixed with live application data or across distinct synthetic runs. Training subprocesses clear `PYTHONPATH`, set `PYTHONNOUSERSITE=1` and restrict BLAS/OpenMP threads to 1.

## Incident boundaries

Every incident read and write joins owned applications. Evidence attachments verify that the target `log`, `alert`, or `anomaly` belongs to the exact same `application_id` (foreign references return `404`), preventing cross-tenant evidence probing. Viewer accounts have read-only access. All user-supplied text fields (`title`, `summary`, `note`, `root_cause`, `resolution`, event messages) pass through `redact()` before storage and render as text in React. Editing a verified solution or reopening an incident automatically clears `solution_verified`.

## Assistant boundaries

Assistant queries require an authenticated session, browser write guards, and explicit `consent=true`. Every retrieved corpus query filters strictly by `Application.owner_id == user.id` (and optional owned `application_id`). Raw questions are not persisted in `audit_logs`. Returned snippets pass through `redact()` and control-character stripping and render exclusively as React text nodes. Prompt-injection and unsafe instruction patterns in both queries and stored logs are detected and surfaced as `flagged=true` warnings rather than acted upon. No data leaves the loopback server.

## Report boundaries

Report previews, downloads, and schedule operations are strictly owner-scoped (`404` on foreign applications or schedules). Viewer accounts can view and download their own reports but cannot create, modify, run, or delete schedules (`403`). PDF generation escapes string delimiters and strips non-printable bytes; CSV cells prefix formula triggers (`=`, `+`, `-`, `@`, `\t`, `\r`). Downloads disable caching and send `X-Content-Type-Options: nosniff`. No external mail or object storage is contacted.

Saved report snapshots and backups contain owner data. Automatic generation requires an active Developer or Admin. Disabling a schedule keeps its latest snapshot available to the owner. Deleting the schedule deletes the saved snapshot. Backups contain session data and must remain private outside synchronized folders.

## Local verification and review

Handled API responses under `/api/v1/` include `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` and `X-Frame-Options: DENY`, including middleware rejections. This response policy does not cover the Vite document, WebSockets or failures before routing.

The [review brief](REVIEWER_HANDOFF.md) is provided for an independent assessor. Internal regression results do not constitute independent sign-off. Use `scripts/package_review.py` with the project interpreter from a clean committed checkout to create a local source ZIP and a JSON manifest in the ignored `review` directory. Check every included path before sharing with an approved recipient.
