# LogMind AI · Local validation and review status

**98 tests passed.** The hybrid detector recovered all 30 synthetic episodes. Five-minute controlled trials passed up to 100 events/s on the low-memory profile and 200 events/s on the original two-producer workload. See the [latest workload results](LOAD_TEST_RESULTS.md) for measured rates, separate two-producer coverage and pressure stops. Independent assessment and multi-host deployment remain open.

**Scope** Windows, loopback networking, one application worker and isolated synthetic data. The project owner requested local testing and a handoff for an independent security reviewer. No live deployment, third-party access or external code submission was performed.

## Anomaly detection

New models use the hybrid decision described in the [API reference](docs/API.md#hybrid-decisions). The original Isolation Forest and three-sigma baseline are still evaluated separately. Changing the decision layer lets the system catch a large single-feature change even when the forest score stays below its cutoff. It also requires corroboration for high forest scores that would otherwise produce alerts on their own. Previous model artifacts continue using their original logic until retrained.

The trainer fits all statistics and bounds on the first 120 minutes. Each held-out interval contains 30 minutes, six two-minute episodes and 18 normal minutes. All three policies see exactly the same windows. The two added seeds vary the event samples and rates, but use the same six scenario types as the original generator. Labels are used for evaluation only.

| Seed | Base events/min | Forest F1 | Baseline F1 | Hybrid F1 | Hybrid episode hits | Baseline / hybrid false positives |
|---|---:|---:|---:|---:|---:|---:|
| 42 | 10 | 0.700 | 0.960 | 0.960 | 6/6 | 1 / 1 |
| 17 | 6 | 0.762 | 0.960 | 1.000 | 6/6 | 1 / 0 |
| 91 | 15 | 0.636 | 0.889 | 0.889 | 6/6 | 3 / 3 |
| 203 | 8 | 0.762 | 0.960 | 1.000 | 6/6 | 1 / 0 |
| 514 | 12 | 0.762 | 1.000 | 0.960 | 6/6 | 0 / 1 |

| Pooled over 150 held-out minutes | Forest | Three sigma | Hybrid |
|---|---:|---:|---:|
| Episodes detected | 21/30 | 30/30 | 30/30 |
| True positives, minutes | 38 | 60 | 60 |
| False positives, minutes | 7 | 7 | 6 |
| False negatives, minutes | 22 | 0 | 0 |
| Precision | 84.4% | 89.6% | 90.9% |
| Recall | 63.3% | 100% | 100% |
| Pooled F1 | 0.724 | 0.945 | 0.952 |

The hybrid policy produced one fewer false positive overall. It tied the baseline on two datasets, improved on two and lost on one. This is weak evidence of a difference with the baseline. Both the baseline and hybrid detected all 12 episodes across the two new seeds, with one false positive each. There is no demonstrated advantage on those two seeds combined. Production accuracy requires separate labeled traffic and an agreed cost for false positives and missed incidents.

### Using the changes

Select **Machine learning**, choose an application and train a new version to enable hybrid decisions. Existing stored versions and alert histories remain intact. Check the active row, then expand a timeline finding to compare its trigger, raw forest score, threshold and feature deviations. No existing user model was silently replaced.

## Security review status

The internal suite covers ownership, browser write guards, revoked sessions and keys, roles, redaction, stream permissions, report downloads and recovery. A new response-policy test checks authenticated success, unauthenticated access, origin rejection and validation errors. The application sets no-store, nosniff, no-referrer and frame denial on handled API responses. The test checks that submitted passwords are absent in the response body.

**Independent review pending.** The [review brief](docs/REVIEWER_HANDOFF.md) defines evidence, test boundaries and sign-off fields. The local source ZIP is accompanied by a separate SHA-256 manifest. Its hashes allow integrity checks against the supplied files. They do not certify source security or reviewer identity.

## Deployment boundary

The Docker CLI is installed but the local engine was unavailable. No PostgreSQL installation was found. The application retains its single SQLite-backed API worker. The local load fixture uses a real HTTP listener, two independent writer processes and concurrent session reads. It does not verify multiple API replicas, remote networking, broker delivery, database failover or service recovery across machines. See [deployment checks](docs/LOCAL_DEPLOYMENT.md) for what remains.

## Local HTTP results

The 60-second trial with `--batch-size 20` passed. Two independent producers each submitted 60 batches on loopback. All 2,400 events were present after shutdown. Two authenticated readers completed 120 requests with account scope checked. Both account counts and error totals matched in analytics and reports, the pending queue was empty and SQLite quick check passed. The minimum sampled system memory available was 904 MiB.

| Operation | Requests | p50 ms | p95 ms | p99 ms |
|---|---:|---:|---:|---:|
| Producer A | 60 | 32 | 63 | 110 |
| Producer B | 60 | 32 | 79 | 125 |
| Log search | 40 | 16 | 47 | 47 |
| Dashboard overview | 40 | 31 | 47 | 94 |
| Report preview | 40 | 47 | 63 | 109 |

**Historical two-producer attempts before the resource audit.** The 200 events/s attempts stopped when memory fell to 757 and 756 MiB. The lower 40 events/s attempts stopped at 745 and 758 MiB. All were below the existing 768 MiB floor. This is system-wide availability. It does not identify the process responsible. No interrupted attempt counts as a completed run. Repeat on a local host with spare memory using the [load instructions](docs/LOCAL_DEPLOYMENT.md). The earlier 100,000-event serial test measured a different workload.

## Regression evidence

- Backend 61, SDK 16, frontend 8 and Edge 13 passed, for 98 total. The final Edge run covered active versus historical model labeling, detection evidence and alert delivery. An initial duplicate active label in the history view was fixed before the rerun.
- Ruff, ESLint, TypeScript and the production build passed. Both regular local readiness endpoints returned ready at revision 0010 after the development servers restarted.
- These checks support the Windows local workflow. Extended mixed-load acceptance, external production testing, independent security sign-off and multi-host deployment remain open.
