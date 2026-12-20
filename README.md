# Gospel Lens

Reflect on everyday choices through passages from the four Gospels and a saying from the noncanonical Gospel of Thomas. Read in English or Swedish. Published sources and AI-assisted notes appear separately.

**Cursor agents** should start with the [v2.1 implementation prompt](docs/CURSOR_PROMPT.md). The [Gospel Lens handoff](docs/README.md) indexes the product decisions, bilingual samples, model tests and reader support research.

## Upgrading an existing installation

> **Release hold for the shared installation.** Build and test a fresh Gospel Lens database locally. Keep the existing database and volume intact. No merge, deployment or VPS access is authorized. See the [pre-launch plan](docs/CURSOR_PROMPT.md).

The API and worker use the following candidate settings for evaluation. Existing environment values override the code defaults. Validate strict schema support, cost and writing quality in both languages before adopting these models.

```dotenv
OPENROUTER_CHAT_MODEL=openai/gpt-5.6-terra
OPENROUTER_DAILY_MODEL=openai/gpt-5.6-sol
PROMPT_VERSION=v4
OPENROUTER_APP_TITLE=Gospel Lens
```

Reflect and translations of older notes use the chat model. New shared Daily readings use the optional Daily model. If you omit the Daily setting or leave it blank, all three use the chat model. Both models must support strict JSON schema. The embedding model and vector dimensions stay the same.

- Use the [read-only SQL report](docs/Thomas-preflight.sql) on compatible local fixtures and verify the new corpus as described in the [implementation prompt](docs/CURSOR_PROMPT.md). **Never run initial ingest on a populated database.**
- Schema initialization adds `daily_supplements` and leaves existing entries intact. Opening a legacy daily in Swedish can trigger a paid translation. Successful results are cached, but failures may incur additional charges on later visits.
- Svenska 1917 is bundled as a read-only verse index keyed by database references. The fresh database needs embeddings for the complete active corpus. Sources and fallback behavior are documented in [the review](docs/GOSPEL_LENS_REVIEW.md#source-integrity).

## Checks

Run these baseline checks in a disposable, clean checkout without a developer environment file, secrets or access to live services. Use a Python 3.12 virtual environment and disable Next.js telemetry. Dependency installation needs package registry access. The unit tests use no provider key or live database. These checks do not start Compose or certify that the current dependencies are safe for release.

```bash
python -m pip install -r apps/api/requirements.txt
PYTHONPATH=apps/api python -m unittest discover -s tests/unit -v
cd apps/web
npm install
NEXT_TELEMETRY_DISABLED=1 npm run build
```

## Stack

- **apps/api** — FastAPI, Postgres 16 + pgvector, OpenRouter
- **apps/web** — Next.js 14, Tailwind, TanStack Query
- **apps/worker** — APScheduler daily generation
- **scripts** — ingest, UMAP rebuild, daily CLI

## Local development and shared-host safety

The [Cursor prompt](docs/CURSOR_PROMPT.md) starts with the offline Thomas regression. Use the [isolation checks](docs/DEPLOYMENT.md#before-a-local-database-build) before starting a disposable database. Use synthetic data, local provider doubles and a clean, explicitly selected test environment. Keep real credentials and the diverged WSL working tree out of this process.

**Do not run the legacy transfer script or a routine rebuild on the shared VPS.** The script copies working-tree files and builds on the target. An override can expose ports, and changing the Compose project can select an empty volume. The current ingest can delete existing sources. See the [security findings](docs/SECURITY_REVIEW.md) and [release checklist](docs/DEPLOYMENT.md#future-release-checklist).

### Automatic daily generation

On the reviewed code, the API and worker both initialize the schema. The worker schedules Daily at `DAILY_GENERATION_TIME_UTC` (default 06:00 UTC). `RUN_DAILY_ON_STARTUP` and `ENSURE_DAILY_ON_API_STARTUP` default to true. Disabling both leaves the scheduler active. Opening Daily can still generate a missing reading for today or tomorrow. Opening an older entry in Swedish can request a translation. The [Cursor task](docs/CURSOR_PROMPT.md) requires read-only GETs, explicit readiness checks and bounded worker jobs before release.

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
