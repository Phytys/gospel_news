# Gospel Lens container checks

This page covers local testing and image evidence. Use the [operations guide](CURSOR_PREFLIGHT.md) for inventory or an owner-requested switch. Never copy a working tree or build on the VPS.

## Configuration tests

From the repository root with Python 3.12 and the Docker Compose v2 plugin, run the following check. It renders a temporary copy of the exact Compose file with synthetic variables and no inherited environment file. It creates no Docker resources.

```bash
python -m unittest discover -s tests/infra -v
```

The tests cover required image and role inputs, service-specific credentials, proxy-facing loopback ports, private database networking, restart behavior, resource controls and examples of unsafe overrides. Keep the original project and its volume intact. The separate [release file](../infrastructure/gospellens114.compose.yml) uses a new project with an explicitly named candidate volume. Never restart against this configuration without separately verifying the actual data directory ownership and image compatibility. A database bootstrap account can create a **new disposable** cluster. Changing bootstrap variables will not provision the runtime roles, update existing passwords or certify an existing cluster.

## Reproducible builds away from the shared host

Use an isolated build machine with Docker BuildKit and sufficient free resources. Check that the selected local Docker socket and image tags belong to this run. Choose fresh tags to avoid replacing another image. The example tags match the placeholders in the environment template. The commands below produce local artifacts only.

```bash
unset DOCKER_HOST DOCKER_CONTEXT DOCKER_TLS DOCKER_TLS_VERIFY DOCKER_CERT_PATH
local_docker() { docker --host=unix:///var/run/docker.sock "$@"; }
local_docker info --format '{{.ServerVersion}}'
local_docker build -f apps/api/Dockerfile -t gospel-lens-api:local .
local_docker build -f apps/worker/Dockerfile -t gospel-lens-worker:local .
local_docker build -f apps/web/Dockerfile -t gospel-lens-web:local apps/web
local_docker build -f apps/db/Dockerfile -t gospel-lens-db:local apps/db
DB_IMAGE="$(local_docker image inspect --format '{{.Id}}' gospel-lens-db:local)"
printf '%s\n' "$DB_IMAGE"
```

[Compose](../docker-compose.yml) pins the full local database image ID. Its `pull_policy: never` requires the exact preloaded artifact. This ID identifies a platform-specific image configuration and differs from a registry manifest digest. Only the build instructions and test evidence are in Git. No database image was published. A rebuild may have a different ID even with the same parents.

When testing a replacement, set the literal `db.image` in a disposable checkout to the new full ID. Do not start the stack. Run the [restore drill](CANDIDATE.md#backup-and-restore-drill) with that same `DB_IMAGE` and scan all four local images. Keep the candidate pin, reviewed scan and restore report together. The evidence tests reject mismatches. Recheck the approved artifacts and loaded IDs independently before any future switch. Never use a tag as a fallback.

In an environment with an intercepting package proxy, trust the approved proxy certificate only during dependency installation. Use a temporary Dockerfile copy and BuildKit secret mount for the certificate. Keep TLS verification enabled. Never copy a certificate bundle, token, local environment or private input into a build context. The web build must use the same origin for API calls.

The root context excludes the offline corpus builder and UMAP. The Python images install only the hashed runtime wheels. To reproduce the dependency review, use `uv` and `pip-audit` from the repository root. Package metadata requests require registry access. This check covers Python packages and excludes base OS packages.

```bash
uvx pip-audit --disable-pip --require-hashes -r apps/api/requirements.runtime.lock
uvx pip-audit --disable-pip --require-hashes -r apps/api/requirements.txt
```

For intentional dependency updates, edit the corresponding `.in` files in `apps/api` and run the two commands recorded at the top of their generated files, runtime first. Recheck both locks, run the test suites, and rebuild and scan the final images.

## WSL candidate checks

The operator reported these local builds of `4ed7a34` and verified them at `86dc904`. The [standalone switch file](../infrastructure/gospellens114.compose.yml) pins those IDs. The root Compose file, [checked-in scan](evidence/images.json) and [restore](evidence/restore.json) remain paired with their earlier build. Never relabel an old report.

| Service | Reported WSL image ID |
|---|---|
| API | `sha256:2d6fbbbfb7b9ad1bbbb9054e331367e45ebf8b0ca6ec2be2bb4e1b207b789645` |
| Worker | `sha256:41156c296b2f3b75fc84c588d9c68b960752d0f5892b98b2009820654c481d77` |
| Web | `sha256:1a87629f0259075f02bed73c80786fa7553e3c31a2760644df4ffd7e8553503d` |
| Database | `sha256:559e6a8d3b44c30e778a55b4d7fb23642f94084bed1a1128e77050bcabfb7e56` |

The operator reported strict restore of 4,684 texts and vectors including 114 Thomas sayings, no neighbor errors or restarts, and a scan with 3 Critical and 32 High IDs with no listed fixes. The matching reports stay on the workstation. These findings remain open. The steps below reproduce local checks when needed.

1. Use a disposable clean PR checkout on WSL. Confirm the local socket, the four full IDs and unchanged image inputs since `4ed7a34`. Set `DB_IMAGE` to the database ID above and change only this disposable checkout’s `db.image` to match. Do not start Compose.
2. Run the [strict restore drill](CANDIDATE.md#backup-and-restore-drill) without `--fixture-only`. Require exit 0, two identical verified corpus summaries, and the final `RESTORE_EVIDENCE` line after cleanup. Keep the actual command and the matching corpus summary as `command` and `verified_before_and_after` in the new report.
3. Separately [scan all four images](#repeat-the-scan) by the full IDs above. Exit 2 still requires security review. Keep the resulting JSON, strict restore report and candidate pin together in the disposable checkout. Run `python -m unittest discover -s tests/infra -v` against them. Report mismatches and unresolved advisories. The reproduction steps above are local. Use the [operations guide](CURSOR_PREFLIGHT.md) for the separate host task.

## Image scan

**Review required.** Grype 0.124.0 scanned all four Linux amd64 filesystems using the same advisory database as the [previous scan](https://github.com/Phytys/gospel_news/blob/8bc400093907e21ec98bb0802dc48da511edbc62/docs/evidence/images.json), built on 2026-12-20 at 06:18 UTC. The [new inventory](evidence/images.json) records the exact image IDs, scanner details and package matches. Across the four images, distinct Critical advisory IDs fell from 4 to 3 and distinct High IDs fell from 40 to 32. All remaining matches at these severities involve Debian packages. Grype lists no fixes for them in this snapshot. No finding was suppressed.

| Image | Critical matches before → after | High matches before → after | High matches with fixes before → after |
|---|---:|---:|---:|
| API | 2 → 2 | 61 → 61 | 0 → 0 |
| Worker | 2 → 2 | 61 → 61 | 0 → 0 |
| Web | 4 → 2 | 28 → 60 | 0 → 0 |
| PostgreSQL with pgvector | 9 → 9 | 115 → 105 | 10 → 0 |

Rows count package and advisory pairs. One advisory can appear on multiple packages in several images. The total High pair count **increased from 265 to 287**. Neither count measures exploitability. Keep the release blocked pending review of the remaining exposure and an up-to-date rescan of the actual release artifacts.

### Base image decisions

- **PostgreSQL.** The current pgvector PG16 image still carried the older packages. The [database build](../apps/db/Dockerfile) keeps its pgvector 1.0.0 files and license, with the [updated official PostgreSQL 16 Trixie runtime](https://github.com/docker-library/repo-info/blob/6971bfc5fea02330982498b80526d8a823a09940/repos/postgres/remote/16.md). Both parents are pinned by digest. The offline copy requires identical PostgreSQL package versions, UID/GID 999, the PG16 data path and the expected extension version. The build checks the [glibc update](https://security-tracker.debian.org/tracker/DSA-6693-1) on libc6, libc-bin, libc-l10n and locales, and the [shadow update](https://security-tracker.debian.org/tracker/DSA-6714-1) on login.defs and passwd. The installed versions were `2.41-12+deb13u6` and `1:4.17.5-0+deb13u1` respectively. The [synthetic restore](evidence/restore.json) used this exact build with PostgreSQL 16.16. Existing volumes were never attached.
- **Web.** Keep Node 24.24.0 and move the [build and runtime](../apps/web/Dockerfile) from Bookworm to Trixie for the [glibc Critical fix](https://security-tracker.debian.org/tracker/CVE-2026-5450) and a common Debian 13 base. The web image lost six High IDs but gained four in the util-linux family and six in SQLite, increasing unique web High IDs from 16 to 20. These ten were already present in the other images. Review the additional web exposure before approval. The standalone runtime still excludes npm and Yarn. Root, static assets and JavaScript returned 200 under UID 1000 with a read-only filesystem. Both browser widths passed with files and Node extracted from the tested image.
- **API and worker.** Retain the current pinned Python 3.12 Trixie base. The unchanged image IDs were scanned again. The install steps in the application builds used a temporary CA mount. The recorded Dockerfile hashes refer to the checked-in recipes and detect drift. They do not authenticate the build process.

### Outstanding advisories

The two Perl Critical IDs [CVE-2026-151128](https://security-tracker.debian.org/tracker/CVE-2026-151128) and [CVE-2026-151129](https://security-tracker.debian.org/tracker/CVE-2026-151129) appear on all four images. Offline package and file checks found `/usr/share/perl/5.40.1/Module/Load.pm` in the database image only. The other three had `perl-base` with no matching module found under `/usr` or `/opt`. PostgreSQL also contains libxml2 `2.12.7+dfsg+really2.9.14-2.1+deb13u3` with [CVE-2026-6653](https://security-tracker.debian.org/tracker/CVE-2026-6653). Keep the inventory intact. Check vendor updates and actual use of affected functionality before deciding whether any remaining risk is acceptable. No exception has been granted.

**Exposure review for the [recorded images](evidence/images.json) only.** The [Debian tracker](https://security-tracker.debian.org/tracker/) lists a vulnerable Trixie source package for each of the 35 IDs. Versions and binary contents can differ. The two Perl findings require unsafe input to module loading. The XML finding concerns parsing an internal DTD. A review of the application source found no direct use of Perl module loading or SQL/XML parsing in reader routes. Check PostgreSQL's available functions, extension grants and actual input paths before ruling out indirect use.

A read-only check of the four saved image filesystems confirmed the module and libxml2 were present only in the database image. Of 32 High IDs, 20 occur on all four images and 12 only on the database. All four include the SQLite library, with no `bin/sqlite3` shell found. All four also include `infocmp`, `mount` and `nsenter`. The database includes Kerberos libraries. No `krb5kdc` or `tpm2daemon` executable was found. Non-root users, dropped capabilities, read-only roots and a private database reduce exposure. The operator reported the same module and library locations for the WSL builds. Retain all findings pending review.

### Repeat the scan

Use the local engine function and fresh build tags above. Check the database ID against Compose. Preload a verified Grype binary and advisory database separately. Allow room for the unpacked advisory database and an exported image. Run off-host, separately from the restore drill.

```bash
python scripts/scan_images.py \
  --api "$(local_docker image inspect --format '{{.Id}}' gospel-lens-api:local)" \
  --worker "$(local_docker image inspect --format '{{.Id}}' gospel-lens-worker:local)" \
  --web "$(local_docker image inspect --format '{{.Id}}' gospel-lens-web:local)"
```

The [scanner wrapper](../scripts/scan_images.py) uses the local socket, disables updates and external lookups, and checks image identity before reporting. Exit 2 with JSON means review required. Exit 1 means incomplete. Exit 0 means no High or Critical matches in that scan. None establishes that an image is safe to deploy.

## Runtime contract

[Compose](../docker-compose.yml) requires the exact prebuilt database image plus `API_IMAGE`, `WORKER_IMAGE` and `WEB_IMAGE` references already available to the verified engine. Review production artifacts by immutable digest before any authorized release. The deployment script is disabled. See [the environment example](../.env.example) for names only.

| Service | CPU quota | Memory | PID limit | Access |
|---|---:|---:|---:|---|
| PostgreSQL | 0.75 | 512 MiB | 64 | Internal network only. No host database port. |
| API | 0.50 | 384 MiB | 48 | Loopback host port from `API_PUBLISH_PORT`, default 8000. Only `gospel_api` credentials. |
| Worker | 0.25 | 256 MiB | 32 | No published ports. Only `gospel_worker` credentials. |
| Web | 0.50 | 384 MiB | 48 | Loopback host port 3000. No database or provider credentials. |

The requested limits total 2 CPUs, 1,536 MiB and 192 tasks (including threads) for one instance of each service. Bounded local logs allow three 5 MiB files per service. The API and worker each use one process with a three-connection pool and no overflow. Six potential application connections leave room under the configured PostgreSQL ceiling of 30 for reserved slots and maintenance. These figures exclude operational overhead, build work, extra replicas, overlapping releases, WAL, data files, backups and resource needs of other apps.

`PROVIDER_ENABLED` controls the API. The worker requires both `WORKER_PROVIDER_ENABLED` and `DAILY_ENABLED`. The two independent keys share the limits `PROVIDER_DAILY_CALLS` and `PROVIDER_DAILY_CENTS`. All switches default off and both budgets default to zero. API readiness checks `/ready` at 127.0.0.1, so that address must be in `TRUSTED_HOSTS`. The worker probe checks event-loop liveness only. Readiness is independently checked before paid work. The web health check exercises the root page even when the API is unavailable.

## Verification limits

Local image checks used an isolated build with a temporary proxy CA mount. The Python services imported as non-root users with no effective capabilities and a read-only filesystem. The web image served the root page and static assets in a network-isolated container. A separate disposable PostgreSQL check used memory-backed data and no host ports. A separate create-only Compose check resolved the exact database ID without starting the container. No production configuration, data, existing project or volume was used.

**Resource enforcement failed verification here.** The local rootless engine reported no cgroup driver. For example, the disposable database requested 0.75 CPU but its cgroup showed the entire sandbox quota of 4 CPUs. Docker configuration values alone do not prove isolation. Repeat the strict [local rehearsal](../scripts/test_isolation.py) on an engine with delegated CPU, memory and PID controllers. Any fixture-only run is limited to functional evidence.

Before release, verify actual limits on each container and observe the synthetic neighbor under controlled load. Independently validate the [network and proxy controls](SUBDOMAIN_DEPLOYMENT.md). Dedicated bridges isolate membership but leave outbound routes on the edge networks. The [scan](#image-scan) requires review. No destination allowlist, host disk quota or shared-host capacity has been demonstrated here. Keep the release blocked until those checks pass.
