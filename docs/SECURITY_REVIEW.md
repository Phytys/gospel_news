# Gospel Lens security review

**Historical review.** For a requested inventory or switch use the [operations guide](CURSOR_PREFLIGHT.md). The [earlier findings](https://github.com/Phytys/gospel_news/blob/671b0e43d7777f45db0a5af72ac43dcd7bc75942/docs/SECURITY_REVIEW.md) describe the branch before the fixes. This report covers local code and disposable tests. No production service, database, user activity or shared-host capacity was inspected.

## What changed

| Area | Candidate behavior | Further evidence needed |
|---|---|---|
| Thomas and data integrity | [Pinned sources](../apps/api/app/ingest_pipeline.py), offline [atomic build](../apps/api/app/candidate.py) and a versioned readiness manifest. Changing the source, map or embedding tables invalidates readiness. No destructive ingest or automatic schema setup. | Approved snapshots and real model vectors, reviewed retrieval and map, independent backup and restore, and a separately authorized switch. |
| Neighbor safety | [Compose](../docker-compose.yml) uses prebuilt images, per-service resource and log limits, private PostgreSQL and loopback web and API ports. The working-tree deployment path is disabled. | The operator subsequently reported a passing strict WSL drill. Verify effective limits, egress, storage, proxy routing and measured headroom before any release. |
| Administration | No admin or save routes. The API and worker use distinct non-owner database roles and receive separate configuration. Neither may edit the corpus. | Verify real credentials, grants and network isolation independently. Never give either runtime the bootstrap identity. |
| Model work | [Shared PostgreSQL quotas](../apps/api/app/rate_limit.py), bounded timeouts, worker leases, no provider work on reads, and no open database transaction during remote generation. All provider flags default off. | The [off-host comparison](CURSOR_EVALUATION.md) passed schema validation. Verify production routing, price filters, provider-side budget and usage before enabling calls. |
| Dependencies | Locked Next.js 16.5.3, React 19.3.1, Node 24 image and hash-locked Python dependencies. Both npm audits and both Python package audits found zero known advisories in the tested resolutions. | Review the [remaining Debian package matches](CONTAINERS.md#image-scan) and re-scan any replacement. The prior framework severity was a package advisory rating. Application of individual image-optimizer or platform advisories was never established. |
| Privacy | [Ephemeral Reflect](../apps/api/app/services/ask_service.py) and [explicit share previews](../apps/web/src/components/ShareReading.tsx). Only published passages are selected by default. The usage ledger keeps a keyed client identifier. | Confirm [retention, proxy logs, operator disclosures and provider handling](PRIVACY.md). |

## Local evidence

The [rehearsal instructions](CANDIDATE.md) reproduce the checks. The final fixture run used PostgreSQL 16.16 with pgvector 1.0.0, actual pinned publisher files, a deterministic test-only lexical vector per source and a real UMAP fit. No provider, payment or email service was used.

- The original parser reproduced 57 odd labels on the reconstructed fixture. All 114 corrected title and body fingerprints matched the independent SQL reference. The candidate had 3,778 Gospel verses, 792 canonical passages and 114 Thomas sayings. It had 4,684 vectors and 4,684 map points. The API returned all 114 Thomas references, with hidden treasure at 109. Svenska 1917 covered 779 of 792 passages and 3,764 of 3,778 verses.
- The [database test](../tests/integration/test_candidate.py) rejected the wrong role and marker. An injected verification failure rolled back both schema and rows. A repeated build returned the same revision without rebuilding. The runtime denied writes to primary tables and refused a synthetic manifest in production mode. Removing a test map point closed readiness and public reads. The fixture databases were removed after the rehearsal.
- The [verification run](VERIFICATION.md) passed 82 unit tests, 12 isolation guard tests, 19 infrastructure checks including five Compose tests, and separate build and restore phases of the same PostgreSQL integration test. A separate [offline full-model rehearsal](../tests/evaluation/test_full.py) ran the 77-request plan with 1,536-dimensional lexical vectors, real UMAP and simulated responses. It then reused the export for a separate 16-request comparison without repeating embeddings or UMAP. The web production build, type checks and [headless browser journeys](../tests/web/privacy.py) at 320 and 1,280 pixels passed. Local container smoke checks covered non-root application processes. See the [build and image checks](CONTAINERS.md) for scope.
- The engine reported no cgroup driver. The strict gate stopped before startup. The following measurements come from the [latest fixture-only build and recovery test](evidence/restore.json), with no external network on the disposable database containers. The test process ran on the development machine. A synthetic database query does not measure another web app's behavior.

| Phase | Neighbor samples | p95 query latency | Errors | Sampled peak candidate DB and WAL | Sampled peak clients |
|---|---:|---:|---:|---:|---:|
| Before build | 20 | 0.50 ms | 0 | 24 MiB | 1 |
| During build | 1,351 | 0.37 ms | 0 | 65 MiB | 3 |
| After build | 20 | 1.46 ms | 0 | 65 MiB | 1 |
| Backup and restore | 20 | 0.38 ms | 0 | 49 MiB | 2 |
| Restored API checks | 20 | 0.18 ms | 0 | 49 MiB | 2 |

The declared threshold was 100 ms p95 with zero errors or restarts. Both synthetic data fingerprints were unchanged. There were no restarts or OOM kills. Host CPU, memory, process and disk limits remain unverified. No load or availability check ran against Echo, SpendZEC or any other real app.

## Daily regression cases for Cursor

| Scenario | Earlier behavior | Verified locally |
|---|---|---|
| Missing today or tomorrow | Generation could start on the first read | 404, zero model calls |
| Three simultaneous Swedish reads without a supplement | Three sequential attempts on provider failure | Three English fallbacks, zero model calls |
| Prepared Swedish and English editions | Previously translated on demand when needed | Stored notes only, same pair of readings |
| Duplicate worker or unavailable provider | Risk of delays and repeated spend | Duplicate day claim denied, existing publication retained, failures counted and cooldown enforced |

## Separate release and product decisions

The owner selected a separate clean candidate. Reader activity and the contents of the old archive have not been independently verified. Preserve the original database and volume. Never assume that they can be deleted. Keep affected material unavailable in a rollback.

The [release checklist](DEPLOYMENT.md#future-release-checklist) requires separate authorization, effective host limits, an independently verified backup and restore, real embeddings, bilingual review and [network and proxy checks](SUBDOMAIN_DEPLOYMENT.md). No merge or deployment is authorized by a test result.

[Reader support](READER_SUPPORT.md), subscriptions and email are proposals. They are outside the current release decision. No checkout, paid access or delivery endpoint is active.
