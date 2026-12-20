# Gospel Lens security review

**Decision for [PR #1](https://github.com/Phytys/gospel_news/pull/1) at [e42fcd2](https://github.com/Phytys/gospel_news/tree/e42fcd2bdf2e627c828d539be6d2d98bd884f98f) — hold release.** The updated handoff changes documentation only. The findings below remain open until implementation and verification. Use the [Cursor task](CURSOR_PROMPT.md) for local work. This review did not access the VPS. Its configuration, available resources and live exposure remain unverified.

## What was checked

- Compared the PR with `9f627cb`. Rendering [Compose](../docker-compose.yml) with placeholders and again with alternate API and PostgreSQL host ports kept every published port on `127.0.0.1` and every service on `unless-stopped`. The PR leaves the Compose file, Dockerfiles and volume definition unchanged. The review found no host networking, shared external network or Docker socket mount in that file. A local override can change these results.
- All 12 unit tests, the production web build on local Node 24 and the whitespace check passed. The build used locally resolved packages. The [web image](../apps/web/Dockerfile) specifies Node 20. Neither a full image audit nor a production capacity test was performed.
- An isolated PostgreSQL 16 instance with pgvector, fixture readings and a fake provider reproduced the Daily behavior below. No real model requests, payments or mail were sent. Billing and subscriptions are plans and sample screens.

## Findings that block release

### 1. Wrong target or damaged corpus

The reported installation has 57 mislabeled Thomas records. A corrected parser leaves existing records unchanged. [Ingest](../apps/api/app/ingest_pipeline.py#L219-L229) defaults to clearing sources and committing before replacement. The [map rebuild](../apps/api/app/services/umap_rebuild.py#L54-L60) also commits deletion early.

**Required for release.** An isolated fresh candidate passes all 114 fingerprints, canonical coverage, vector and map checks. Wrong or partial targets fail before any write. API, worker and map refuse an unverified candidate. The original volume stays intact.

### 2. Interference with neighboring services

The legacy [transfer script](../scripts/deploy-vps-rsync.sh#L26-L45) copies a working tree, including potential overrides, infers the project and builds on the server. Compose sets no CPU, RAM, PID or log bounds. [SQLAlchemy](../apps/api/app/db.py#L10-L15) permits 60 connections per process. Two API workers alone could request 120. The local test database allowed 100 total. These are capacity limits. Actual usage was not measured.

**Required for release.** Verify actual runtime limits, total pool budgets, disk and I/O headroom and graceful failure against a synthetic neighbor. Build images and compute vectors and UMAP off-host. Follow the [isolation and recovery checks](DEPLOYMENT.md).

### 3. Administration and secrets

The [API](../apps/api/app/routers/v1.py#L164-L212) exposes token-protected ingest, generation and map rebuild. [Settings](../apps/api/app/settings.py#L11-L20) accept a placeholder admin token. API and worker [load the entire environment file](../docker-compose.yml#L18-L40) and [initialize schema](../apps/api/app/db.py#L25-L33). Both received the PostgreSQL bootstrap credentials in the placeholder configuration. The root build context lacks a tracked `.dockerignore`.

**Required for release.** Remove maintenance routes from the public service. Separate offline setup from runtime roles. Deny cross-database writes and reads. Inspect image contents, secret scope and runtime permissions. Test direct and proxied requests against local fixtures.

### 4. Availability and provider cost

[Daily reads](../apps/api/app/routers/v1.py#L86-L113) can initiate paid work. [Day locks](../apps/api/app/services/daily_service.py#L129-L153) span provider I/O. [Map queries](../apps/api/app/services/map_service.py) use embeddings. The [Ask limiter](../apps/api/app/rate_limit.py) operates separately in each process. Its client identity depends on proxy handling.

**Required for release.** Keep GETs read-only, bound queues and retries, and release database connections before remote calls. Enforce shared rate and spend limits and independent maintenance controls. Include scheduled work and every provider path.

### 5. Unsupported web dependencies

A production npm audit of the locally resolved tree flagged [Next.js 14.2.35](../apps/web/package.json#L16) at critical severity and its nested PostCSS 8.4.31 at high severity. Applicability depends on platform and features. No exploitability test was performed. [Next.js 14](https://nextjs.org/support-policy) and [Node 20](https://nodejs.org/en/about/previous-releases) are out of support. Neither dependency tree has a committed lockfile.

**Required for release.** Select supported, patched releases, lock both dependency trees, audit the resulting images and run compatibility checks. Block release on unresolved applicable high or critical findings.

### 6. Private reflections

[Ask](../apps/api/app/services/ask_service.py#L58-L79) retains commentary and source selections with prompt storage disabled. [Save](../apps/api/app/routers/v1.py#L149-L161) relies on a UUID. [Sharing](../apps/web/src/components/Reading.tsx#L25-L38) includes personal notes and all questions, even those outside the current view.

**Required for release.** Default to ephemeral private use and source-only sharing. Verify consent, ownership, the exact share preview and redaction in errors, logs and caches. See [privacy](PRIVACY.md).

## Daily regression cases for Cursor

Use a disposable local database, an in-process API client and a fake model. Record attempts and inspect only the test database's lock state. Preserve these cases as automated tests when changing the behavior.

| Case | Observed on the reviewed PR | Acceptance after implementation |
|---|---|---|
| Read an older English entry without a supplement | Zero model calls | Zero writes and calls |
| Three concurrent Swedish reads of that entry during a simulated timeout | Three attempts in sequence, each holding a day lock. All returned English. | Zero model calls from reads. Return a labeled fallback. Test cooldown and retry separately in the worker. |
| Read that same day twice in Swedish with a successful fake | One translation cached | Only serve already prepared editions or the fallback |
| Read missing today with both startup flags disabled | One generation attempt | No generation. Show an unavailable state until the authorized worker publishes. Also test tomorrow, startup, cron and recovery. |

The fresh build discards the legacy archive. Keep the missing-day test even if translation is removed. Turning off startup work still leaves the [scheduler](../apps/worker/main.py#L28-L46) active on the reviewed revision.

## Shared domain and future billing

The [API](../apps/api/app/main.py#L35-L51) falls back to wildcard origins when the configured list is empty and enables credentials. Its health response includes the environment and reports success without checking corpus readiness. Require explicit browser origins, verified proxy identity, a same-origin production build and separate readiness. Test sibling-origin isolation even if the sites share a parent domain.

Before enabling payments, verify signed events against the exact order, provider account, mode, amount, currency and paid period. Test disabled checkout with reconciliation still running, duplicate callbacks, revoked download access and uncertain email delivery. Keep financial and reading data separate. These checks cover planned features.

## Limits of this review

The [future release checklist](DEPLOYMENT.md) requires separate authorization, a tested Gospel Lens backup and evidence from authorized monitoring. The [proxy and browser checks](SUBDOMAIN_DEPLOYMENT.md) must use local doubles during implementation. A passing local test cannot certify the shared VPS. Keep checkout, subscriptions and delivery disabled until their separate acceptance tests and owner approvals are complete.
