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

The browser stores a 32-random-byte token in an HttpOnly, SameSite=Strict cookie scoped to /api. Only its SHA-256 digest is stored in SQLite. It expires after 12 hours by default. Change LOGMIND_SESSION_HOURS in backend/.env for newly issued sessions (1–168 hours). Every protected call checks database expiry and active account state. Expired rows are pruned on issuance. Sign-out deletes the current session. **Account → End all sessions** deletes every session for the signed-in account and records a logout_all audit event. It leaves application API keys active. After sign-out or password change the server discards matching outstanding stream tickets and wakes idle sockets for authorization checks. A stream awaiting a reply rechecks before the next batch. See [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html). Password changes check the old password and invalidate every session of that user in one transaction.

This development installation uses loopback HTTP. Secure is disabled for that reason. For an eventual HTTPS deployment enable LOGMIND_SECURE_COOKIE, review origin and host allowlists, use host isolation and configure TLS before exposing anything. Cookies can be shared between services on the same hostname across different ports. Avoid running untrusted localhost services.

## Browser requests and limits

Auth writes require a trusted Origin, a custom X-LogMind-Request header with value 1 and a known body length up to 8 KiB. No cross-origin permission is granted. See [OWASP CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html). The header is a browser request guard, never an authentication secret.

The one-worker instance allows 20 combined registration, login and password-change attempts per rolling minute. A 429 response asks the caller to wait 60 seconds. Logout remains available. A process restart resets this in-memory window. Multi-worker deployment needs shared rate limits and independent per-client protections.

No email verification or recovery workflow exists. Duplicate registration reports that an account exists. Login uses a generic failure message. Validation errors omit submitted values. Do not include credentials in URLs or screenshots. No independent security audit has been performed.

## Application permissions

Admin and Developer can manage their own applications only. Viewer can read their own metadata including key prefixes and dates. All lookups constrain application ownership before resolving children. App heartbeat credentials stop working if the owner becomes inactive or a Viewer. They can work again after privileges return unless revoked or expired.

An issued key contains 32 random bytes encoded after the lm_ prefix. Only its SHA-256 digest, short identifying prefix and lifecycle metadata are persisted. The one-time response disables caching. Keys start masked. Show key reveals the value for up to 30 seconds and the dialog masks it on window blur. Copy key works while masked. Closing the dialog discards its copy. Copying puts the secret on the operating system clipboard. Keep secrets outside source code and Vite settings. Rotate or revoke a lost key. Rotation has no overlap period. For a staged switchover create another key first, update your client and then revoke the old key.

## Phase 19 local verification

The browser write guard requires a single trusted Origin and a single X-LogMind-Request header. Machine writes reject duplicate X-API-Key headers. Owner and viewer tests cover listing, rotating and revoking credentials. The SDK and backend mask LogMind session assignments, OTP and recovery fields and signed URL parameters including sig. Filter secrets before logging since pattern matching cannot identify every format. See [OWASP logging guidance](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html).

Run this offline check from the repository root after Windows setup.

```powershell
& "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe" scripts/check_dependencies.py
```

It checks installed Python requirements and compares installed versions against the backend and ML pins. It also checks the npm dependency tree offline and compares installed versions against package-lock.json. Missing optional platform packages are skipped. Matching versions do not verify package contents or rule out known vulnerabilities.

## Phase 23 dependency updates

On 27 December 2026 the [new OSV scan](phase23-osv.json) returned zero records for 425 distinct package versions. The previous scan returned 24 records. These results apply to the recorded inventory at scan time. Independent assessment remains open.

The backend now pins pydantic-settings 2.16.4 and the test environment uses pytest 9.2.0. The frontend uses react-router-dom and react-router 7.18.8 plus Zod 4.6.7. ESLint 10.17.0 accepts minimatch 11 and removed the last dependency on minimatch 10.2.6. The lock resolves minimatch 11.0.27 without an override.

The scanner includes nested packages marked inBundle when their parent lists them in bundleDependencies. The parent tarball carries the integrity metadata. This covers six additional packages bundled with Tailwind's optional WebAssembly distribution. The scanner requests up to 500 versions per batch and rejects partial results. The offline check matched 42 backend, 6 ML and 301 installed npm entries.

## Phase 22 advisory checks

The [27 December scan](phase22-osv.json) found 24 advisory records across five package versions. The release gate stopped before installation. Records may be aliases. Applicability and independent assessment remain open.

| Package | Locked version | OSV records | Candidate for compatibility testing |
|---|---|---:|---|
| pydantic-settings | 2.13.1 | 1 | 2.16.4 requires widening the Python constraint |
| pytest | 8.4.2 | 2 | 9.2.0 requires a major upgrade |
| minimatch | 10.2.6 | 2 | 11.0.27 requires checking parent packages |
| react-router | 7.13.0 | 18 | 7.18.8 via a matching react-router-dom version |
| zod | 4.3.0 | 1 | 4.6.7 |

The table records the original findings. Phase 23 installed the candidate versions together and repeated the scan.

Run these commands separately from the repository root. The first scans the current files. The second checks a trusted ZIP against its manifest and scans the extracted dependency files before running release tests. Replace the example path with the matching manifest.

```powershell
$python = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
& $python scripts/audit_dependencies.py
& $python scripts/verify_release.py --manifest review/LogMindAI-draft-f74876940f12.json --advisories
```

These commands send package names, ecosystems and versions to the [OSV batch API](https://google.github.io/osv.dev/post-v1-querybatch/). Use them only with public dependency inventories. Normal startup, tests and the offline check do not invoke OSV. The scanner reads backend and ML pins and all npm lock entries, including development and optional platform packages. It verifies expected npm tarball URLs and SHA-512 metadata format. It does not download or authenticate artifacts, inventory unrelated installed tools or check arbitrary SDK consumer environments.

The scanner returns 0 for a complete scan without matches, 1 for findings and 2 for incomplete checks. Only 0 permits the release verifier to continue. A later test failure can also produce a nonzero exit, so retain the printed status. Use the inventory digest to compare scans of the same package versions. Recheck before release because advisory data changes.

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
