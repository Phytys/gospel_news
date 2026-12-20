# Gospel Lens container checks

**Release remains on hold.** Use only a disposable local environment and a clean, reviewed checkout without secrets. Do not copy a working tree or build on the VPS. The [release checklist](DEPLOYMENT.md#future-release-checklist) requires separate approval, a verified project and volume, exclusive resources, a restorable backup and measured host capacity.

## Configuration tests

From the repository root with Python 3.12 and the Docker Compose v2 plugin, run the following check. It renders a temporary copy of the exact Compose file with synthetic variables and no inherited environment file. It creates no Docker resources.

```bash
python -m unittest discover -s tests/infra -v
```

The tests cover required image and role inputs, service-specific credentials, proxy-facing loopback ports, private database networking, restart behavior, resource controls and examples of unsafe overrides. Keep the existing project identity and `pgdata` mount. Never restart against this configuration without separately verifying the actual data directory ownership and image compatibility. A database bootstrap account can create a **new disposable** cluster. Changing bootstrap variables will not provision the runtime roles, update existing passwords or certify an existing cluster.

## Reproducible builds away from the shared host

Use an isolated build machine with Docker BuildKit and sufficient free resources. Check that the selected local Docker socket and image tags belong to this run. Choose fresh tags to avoid replacing another image. The example tags match the placeholders in the environment template. The commands below produce local artifacts only.

```bash
unset DOCKER_HOST DOCKER_CONTEXT DOCKER_TLS DOCKER_TLS_VERIFY DOCKER_CERT_PATH
local_docker() { docker --host=unix:///var/run/docker.sock "$@"; }
local_docker info --format '{{.ServerVersion}}'
local_docker build -f apps/api/Dockerfile -t gospel-lens-api:local .
local_docker build -f apps/worker/Dockerfile -t gospel-lens-worker:local .
local_docker build -f apps/web/Dockerfile -t gospel-lens-web:local apps/web
```

In an environment with an intercepting package proxy, trust the approved proxy certificate only during dependency installation. Use a temporary Dockerfile copy and BuildKit secret mount for the certificate. Keep TLS verification enabled. Never copy a certificate bundle, token, local environment or private input into a build context. The web build must use the same origin for API calls.

The root context excludes the offline corpus builder and UMAP. The Python images install only the hashed runtime wheels. To reproduce the dependency review, use `uv` and `pip-audit` from the repository root. Package metadata requests require registry access. This check covers Python packages and excludes base OS packages.

```bash
uvx pip-audit --disable-pip --require-hashes -r apps/api/requirements.runtime.lock
uvx pip-audit --disable-pip --require-hashes -r apps/api/requirements.txt
```

For intentional dependency updates, edit the corresponding `.in` files in `apps/api` and run the two commands recorded at the top of their generated files, runtime first. Recheck both locks, run the test suites, and rebuild and scan the final images.

## Image scan

The [local image inventory](evidence/images.json) records the exact Linux amd64 image IDs, scanner version, advisory database and package matches. These IDs identify the locally scanned filesystems. A rebuild, new platform or different artifact requires a fresh scan. The builds used a temporary CA mount for dependency installation. Web removes the install tools in its final stage. Its High matches dropped from 50 to 28.

| Image | Critical matches | High matches | High matches with fixes listed |
|---|---:|---:|---:|
| API | 2 | 61 | 0 |
| Worker | 2 | 61 | 0 |
| Web | 4 | 28 | 0 |
| PostgreSQL with pgvector | 9 | 115 | 10 |

Each row counts package and advisory pairs. Several packages can share an advisory. All High and Critical findings are in Debian packages. Grype listed no Critical fixes. Review supported base images and the installed glibc and login packages in the database image before selecting a compatible patched digest. Verify PostgreSQL 16, pgvector, ownership, restoration and the entire test suite again for any replacement. A match does not establish that the app exposes a vulnerability.

Use the local engine function and fresh build tags above. Preload the exact pinned database image and a verified Grype binary and advisory database separately. Allow room for the unpacked advisory database and an exported image. Run off-host, separately from the restore drill.

```bash
python scripts/scan_images.py \
  --api "$(local_docker image inspect --format '{{.Id}}' gospel-lens-api:local)" \
  --worker "$(local_docker image inspect --format '{{.Id}}' gospel-lens-worker:local)" \
  --web "$(local_docker image inspect --format '{{.Id}}' gospel-lens-web:local)"
```

The [scanner wrapper](../scripts/scan_images.py) uses the local socket, disables updates and external lookups, and checks image identity before reporting. Exit 2 with JSON means review required. Exit 1 means incomplete. Exit 0 means no High or Critical matches in that scan. None establishes that an image is safe to deploy.

## Runtime contract

[Compose](../docker-compose.yml) requires prebuilt `API_IMAGE`, `WORKER_IMAGE` and `WEB_IMAGE` references already available to the verified engine. Review production artifacts by immutable digest before any authorized release. The deployment script is disabled. See [the environment example](../.env.example) for names only.

| Service | CPU quota | Memory | PID limit | Access |
|---|---:|---:|---:|---|
| PostgreSQL | 0.75 | 512 MiB | 64 | Internal network only. No host database port. |
| API | 0.50 | 384 MiB | 48 | Loopback host port from `API_PUBLISH_PORT`, default 8000. Only `gospel_api` credentials. |
| Worker | 0.25 | 256 MiB | 32 | No published ports. Only `gospel_worker` credentials. |
| Web | 0.50 | 384 MiB | 48 | Loopback host port 3000. No database or provider credentials. |

The requested limits total 2 CPUs, 1,536 MiB and 192 tasks (including threads) for one instance of each service. Bounded local logs allow three 5 MiB files per service. The API and worker each use one process with a three-connection pool and no overflow. Six potential application connections leave room under the configured PostgreSQL ceiling of 30 for reserved slots and maintenance. These figures exclude operational overhead, build work, extra replicas, overlapping releases, WAL, data files, backups and resource needs of other apps.

`PROVIDER_ENABLED` controls the API. The worker requires both `WORKER_PROVIDER_ENABLED` and `DAILY_ENABLED`. The two independent keys share the limits `PROVIDER_DAILY_CALLS` and `PROVIDER_DAILY_CENTS`. All switches default off and both budgets default to zero. API readiness checks `/ready` at 127.0.0.1, so that address must be in `TRUSTED_HOSTS`. The worker probe checks event-loop liveness only. Readiness is independently checked before paid work. The web health check exercises the root page even when the API is unavailable.

## Verification limits

Local image checks used an isolated build with a temporary proxy CA mount. The Python services imported as non-root users with no effective capabilities and a read-only filesystem. The web image served the root page and static assets in a network-isolated container. A separate disposable PostgreSQL check used memory-backed data and no host ports. No Compose project or production data was used.

**Resource enforcement failed verification here.** The local rootless engine reported no cgroup driver. For example, the disposable database requested 0.75 CPU but its cgroup showed the entire sandbox quota of 4 CPUs. Docker configuration values alone do not prove isolation. Repeat the strict [local rehearsal](../scripts/test_isolation.py) on an engine with delegated CPU, memory and PID controllers. Any fixture-only run is limited to functional evidence.

Before release, verify actual limits on each container and observe the synthetic neighbor under controlled load. Independently validate the [network and proxy controls](SUBDOMAIN_DEPLOYMENT.md). Dedicated bridges isolate membership but leave outbound routes on the edge networks. The [scan](#image-scan) requires review. No destination allowlist, host disk quota or shared-host capacity has been demonstrated here. Keep the release blocked until those checks pass.
