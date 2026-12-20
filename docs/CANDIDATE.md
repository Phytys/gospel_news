# Gospel Lens candidate rehearsal

**Offline build only.** See the [operations guide](CURSOR_PREFLIGHT.md) for a requested switch. The owner chose a separate clean candidate. Actual readership and retention needs are unverified. Keep the original database, archive, IDs and volume intact. No migration, deletion, VPS operation, payment activation or live provider call is part of this procedure.

## Inputs

Use the [local checks](../README.md#checks) and the [pinned source loader](../apps/api/app/ingest_pipeline.py). The small reconstructed Thomas page exercises the parser and the historical bug. Only the matching publisher snapshots are accepted by the builder.

| Local file | Source | SHA-256 |
|---|---|---|
| `web.zip` | [World English Bible USFM](https://ebible.org/Scriptures/eng-web_usfm.zip) | `dfae528874483d02110abf8e3e78a1a9ae395870ba529f461bbdd9bb74374414` |
| `mattison.html` (original page) | [Mattison edition of Thomas](https://www.luminescence-llc.net/gospels/thomas) | `e779861de9f3fdb64263616ed5b3de3c3dd16114f6cb2712e5ab1c58bb85afd7` |
| `mattison.html` (exact article) | Same edition, from the first saying through the colophon | `bb1fe2c45c8bb87a7f4235487bfdd3f6db93551a39fa02025c4bf86f8d7f2558` |

The publisher serves different page layouts. When the original page digest differs, the downloader saves only the exact 65,212-byte article if its independent digest matches. The loader accepts either pinned file, verifies the article bytes and checks each of the 114 titles and bodies. Both forms yield identical records and source IDs. The evaluation plan identifies the article. The historical corpus revision still identifies the original edition.

If permission to access public sources is available, the optional separate command `python scripts/prepare_snapshots.py --download --output /absolute/path/to/new-folder` requests only these two URLs. It requires a new directory outside Git and verifies both digests before writing either file. Prefer saved, verified copies. If the article or the WEB archive changes, obtain a separately reviewed edition. Never weaken the checksum checks to make the import pass.

## Offline rehearsal

Use a clean checkout, Python 3.12 with the [locked dependencies](../apps/api/requirements.txt), a verified local Docker socket and the [reviewed PostgreSQL build](CONTAINERS.md#reproducible-builds-away-from-the-shared-host). Set `DB_IMAGE` to its complete local image ID including `sha256:`. The harness checks that exact ID before and after startup, PostgreSQL 16, pgvector 1.0.0 and a known vector distance. Leave developer environments, live credentials, Docker overrides and remote contexts out of the run. Set `SNAPSHOTS` to the external directory containing the two inputs.

```bash
PYTHONPATH=apps/api python -m app.check_thomas --input "$SNAPSHOTS/mattison.html"
TEST_WEB_PATH="$SNAPSHOTS/web.zip" TEST_THOMAS_PATH="$SNAPSHOTS/mattison.html" \
  python scripts/test_isolation.py --db-image "$DB_IMAGE" -- python -m unittest discover -s tests/integration -v
```

The default check stops before startup if the engine cannot enforce CPU, memory and process limits. For a **functional test only**, `--fixture-only` before the command separator permits disposable fixtures on an engine without those controllers. It cannot certify resource isolation. Do not run stress tests in that mode. The test process itself runs on the local machine. Use only a trusted test command. Keep UMAP and all builds away from the shared host.

The [integration test](../tests/integration/test_candidate.py) exercises the following sequence.

1. The harness creates three memory-backed PostgreSQL instances with separate credentials, isolated Unix sockets, no external networks and no published ports. It checks access boundaries and monitors an old 57-row fixture and a synthetic neighboring database throughout. It removes only the resources created for this run.
2. Reject a wrong target or role and verify that an empty database cannot pass. Inject failure after inserting data and check that all application DDL and data roll back.
3. Build from the pinned snapshots, using **test-only lexical vectors** and a real deterministic UMAP projection. Verify every persisted source, vector association and point. Repeat the build without rebuilding the map or rewriting data.
4. Exercise both runtime roles, source restrictions, bilingual API results, publication, simultaneous Swedish reads, anonymous Ask, quotas and simulated provider failures. Invalidate a map point at the end and confirm that readiness and public reads close. The synthetic database is discarded.
5. Check the neighbor's latency and data fingerprints, peak candidate connections and storage, and container restarts. A PostgreSQL probe measures only this local fixture. No HTTP availability, proxy routing or VPS capacity can be inferred for other applications.

## Backup and restore drill

On a verified disposable local engine with the pinned image already present, the following command runs the build and restore checks together. Allow scratch space for four isolated PostgreSQL containers. Run image scans separately.

```bash
TEST_WEB_PATH="$SNAPSHOTS/web.zip" TEST_THOMAS_PATH="$SNAPSHOTS/mattison.html" python scripts/test_isolation.py --db-image "$DB_IMAGE" --restore-drill
```

Strict mode reads either Docker quota field spelling (`CpuCfsQuota` or `CPUCfsQuota`) and rejects conflicting or missing flags. It checks the effective CPU, memory and process limits inside each disposable database before testing and again after the drill. Each fixture requests 1 CPU, 768 MiB and 64 PIDs. A probe of the smaller Compose database alone cannot certify this drill or the other services.

The [recorded run](evidence/restore.json) used `--fixture-only --restore-drill` to test functionality. This command accepts no source database, destination database, backup path or arbitrary child command. It dumps only the synthetic candidate's public schema into memory and restores it in a transaction on a fourth PostgreSQL instance with a fresh identity, extensions and credentials.

The harness compares ordered binary copies of all eight tables before and after transfer. It rechecks corpus readiness, both archived dailies, Swedish fallback, the full Thomas map and the content of 109. It verifies that a synthetic manifest fails in production mode. Deleting a point in the restored fixture must then close readiness and public reads. The final `RESTORE_EVIDENCE` line appears only after cleanup. Expect fresh timestamps, IDs, table hashes and timing samples on a new run.

Do not use this fixture tool with the live installation. The existing volume, archive, roles, encryption and rollback need a separately authorized [recovery rehearsal](DEPLOYMENT.md#future-release-checklist).

## Builder contract

The [offline builder](../apps/api/app/candidate.py) accepts only a private Unix socket on a local PostgreSQL 16 target. It requires an explicit `DATABASE_URL` using the non-superuser owner `gospel_builder`, a matching `--database gospel_candidate_<16 hex digits>`, independent `--marker gospel-lens-local:<same digits>` matching the database comment, and `--web` and `--thomas` paths. The harness provisions the role boundaries and extensions separately. There is no remote target, fallback DSN or reset option.

Verification is the default. Only `--build` permits installation in an empty schema. Corpus tables, permissions, change guards and the versioned readiness manifest commit together after read-back. Existing schemas can only be verified. When an attempt fails, start with a fresh disposable target. Schema version 1 covers new installations only.

- `--synthetic` requires `APP_ENV=test`. It uses 128-dimensional character n-gram vectors under the explicit fixture model. Production readiness rejects synthetic manifests.
- A future non-synthetic run needs an independently approved offline JSONL export and its SHA-256 via `--vectors` and `--digest`. Use the UUIDs from `source_records`. Each record requires `id`, `input_sha256` for the UTF-8 body, `model`, `version` and a numeric `embedding` array matching configured dimensions. Missing, duplicate, mismatched and malformed results fail. Verify the origin and quality of the export independently. A caller-supplied digest alone cannot establish provenance.
- The builder makes no provider calls. The operator reported a private evaluation export. It has no production approval. See the [off-host evaluation stages](VERIFICATION.md#separately-authorized-model-work). A new schema, real vectors, restoration and cutover need their own operator review. See the [release checklist](DEPLOYMENT.md#future-release-checklist).

## Provider controls

All generation and embedding work defaults off. The API and scheduler use separate enable flags and credentials. Both consult one PostgreSQL ledger. Limits apply over a rolling 24 hours. An Ask or Daily reserves two calls and 60 US cents. Map search reserves one call and two cents. Failures still count. Reservations use input size and output token limits plus provider price filters. They are estimates for admission control. Actual invoices require separate verification. Verify routing support and a provider-side hard billing limit before enabling any external work.

At most two jobs can be active, with a global ceiling of 20 starts per minute and six starts per client per minute. Two recent failures pause admission for up to a minute. Short transactions claim work before remote I/O. Jobs time out at 70 seconds, and abandoned claims expire at 90 seconds. A worker must revalidate its claim, corpus and source selection before publishing. Failed days remain unpublished until a later authorized run. Readers cannot start backfills.
