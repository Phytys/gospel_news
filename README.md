# Gospel Lens

Reflect on everyday choices through passages from the four Gospels and a saying from the noncanonical Gospel of Thomas. Read in English or Swedish. Published sources and AI-assisted notes appear separately.

**For a VPS inventory, backup or switch**, use the [operations instructions](docs/CURSOR_PREFLIGHT.md). For local development, use the [implementation prompt](docs/CURSOR_PROMPT.md). The [handoff](docs/README.md) indexes product decisions and tests.

## Upgrading an existing installation

> The owner's current request determines the operation. For a requested cutover, use the [standalone release file](infrastructure/gospellens114.compose.yml) with the verified images and a separate corrected database. Keep the original project, database and backup intact. No merge is needed.

The [candidate rehearsal](docs/CANDIDATE.md) builds a **new local database** from pinned Gospel and Thomas editions. Preserve the existing archive and volume. The original ingest, transfer, patch and map replacement commands are disabled. The API and worker never create a schema on startup.

The API serves verified readings in English and Swedish. Daily GETs never generate or translate. The worker can publish both editions on a schedule when explicitly enabled. Reflect and map search use the shared [admission limits](docs/CANDIDATE.md#provider-controls). Provider calls are disabled by default.

The [bilingual comparison](docs/CURSOR_EVALUATION.md) selected the same models for English and Swedish. Each request produces both editions.

| Feature | Environment variable | Default |
|---|---|---|
| Reflect | `OPENROUTER_CHAT_MODEL` | `openai/gpt-5.6-terra` |
| Daily | `OPENROUTER_DAILY_MODEL` | `openai/gpt-5.6-sol` |

Missing or blank values use each feature’s own default. Existing nonblank settings override it. To use one model for both, set both variables to the same ID.

## Checks

See the [verification record](docs/VERIFICATION.md), [model plan](docs/evidence/plan.json), [retrieval rankings](docs/evidence/e5.json) and [earlier image inventory](docs/evidence/images.json). Local results alone cannot establish production readiness.

From a clean checkout, use an isolated Python 3.12 environment and Node 24. Install dependencies separately from offline tests. Do not load a developer environment file or real credentials.

```bash
python -m pip install --require-hashes --only-binary=:all: -r apps/api/requirements.txt
PYTHONPATH=apps/api python -m unittest discover -s tests/unit -v
PYTHONPATH=apps/api python -m app.check_thomas --fixture tests/fixtures/Thomas-parser-fixture.html
python -m unittest discover -s tests/isolation -v
python -m unittest discover -s tests/infra -v
cd apps/web
npm ci
npm audit --omit=dev
NEXT_TELEMETRY_DISABLED=1 npm run typecheck
NEXT_TELEMETRY_DISABLED=1 npm run build
```

The infrastructure tests require Docker Compose v2 and render only placeholder configuration. For the built web app, run `python tests/web/privacy.py` from the repository root with Python Playwright and local Chromium. For the full PostgreSQL rehearsal use [these steps](docs/CANDIDATE.md#offline-rehearsal). See [container checks](docs/CONTAINERS.md) for audited dependency locks and off-host builds.

## Stack

- **apps/api** — FastAPI, PostgreSQL 16 with pgvector, optional OpenRouter
- **apps/web** — Next.js 16, React 19, Tailwind and TanStack Query
- **apps/worker** — APScheduler, UTC publication schedule, disabled by default
- **scripts** — offline source preparation and local isolation tests

## Docs

| Doc | Purpose |
|-----|---------|
| [docs/README.md](docs/README.md) | Handoff, repair plan, reader support and bilingual samples |
| [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) | Product thesis & MVP scope |
| [docs/API_SPEC.md](docs/API_SPEC.md) | HTTP API summary |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Postgres tables |
| [docs/PROMPT_RULES.md](docs/PROMPT_RULES.md) | LLM guardrails |
| [docs/PRIVACY.md](docs/PRIVACY.md) | Prompt storage & privacy |
| [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) | Findings, evidence and required regression tests |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Local isolation, future authorization and recovery requirements |
| [docs/SUBDOMAIN_DEPLOYMENT.md](docs/SUBDOMAIN_DEPLOYMENT.md) | Dedicated vhost, proxy trust, cookies and network isolation |

## Security (GitHub)

- Use placeholders in the repository. Keep real secrets, environment files, private records, access details and backups out of commits, images and logs.
- Report suspected credential exposure privately to the owner for authorized revocation and rotation. Never paste the credential in an issue or review.

## License / responsibility

You are responsible for translation rights, legal review, and audience safety choices.
