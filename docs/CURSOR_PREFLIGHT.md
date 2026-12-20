# Gospel Lens on the shared VPS

Start here for operations. Follow the scope of the owner's current request. This file grants no access on its own. The [development prompt](CURSOR_PROMPT.md) and its local-only instructions apply to code development.

| Owner's request | What to do in the same session |
|---|---|
| Inventory | Inspect read-only, report the findings and finish. |
| Backup | Check the inventory, then do only the requested backup and recovery test. |
| Gospel Lens cutover | Check the inventory, stage the corrected database, switch the app, verify it and roll back on failure. One explicit request covers that whole sequence. |

Use the verified SSH profile from the successful backup. Keep credentials, raw configuration, private paths and reader data out of reports and Git. Reuse the existing scan, strict restore and backup records when the artifacts still match. No new evaluation, feature work, merge or provider activation.

## Inventory

Use the previously verified SSH profile and the exact GitHub commit. Stream the [inventory](../scripts/gospel_inventory.sh) without installing anything on the VPS.

```bash
set -o pipefail
git show "$REV:scripts/gospel_inventory.sh" | ssh -o StrictHostKeyChecking=yes "$VERIFIED_HOST" sh -s
```

- Check CPU, RAM, disk, inodes, OOM events and restarts. Allow for image transfer, restore, WAL and temporary overlap. The new stack is limited to 2 CPUs, 1,536 MiB and 192 PIDs. Use current readings and available monitoring. An export is optional.
- Match the original project, containers, images, networks, database mount and restart policies to the prior record. Check port owners and nginx routing for `gospellens.resonancehub.app`. Expect loopback web 3000 and API 8010 with the correct Host header and API path. Check for name collisions. Avoid printing full configurations.
- Observe aggregate metrics only for neighbors. No requests to sibling sites or access to their containers. Keep all other apps, nginx, DNS, firewall and Docker daemon unchanged.

## Stage the cutover

1. Check the existing encrypted backup and recovery record. Reuse an existing successful restore test. If untested, verify the existing backup in isolation off-host before the switch. Leave the encrypted backup and `gospellens_pgdata` in place. Record the old app containers to restart and prepare commands to undo the port switch before stopping anything. Set abort thresholds from current headroom and existing operating limits.
2. Use the [standalone release file](../infrastructure/gospellens114.compose.yml) from the exact GitHub commit requested. Extract it with `git show "$REV:infrastructure/gospellens114.compose.yml"` from the fetched object. If the corrected archive was disposable, recreate it off-host from the verified real embedding export. Transfer only the release file, the verified corrected database archive and the [four prebuilt images](CONTAINERS.md#wsl-candidate-checks) by ID without tags. Verify checksums, available space and loaded IDs. Do not overwrite any tag. No working tree, old dotenv, VPS build, image pull, initial ingest or live-volume copy. Retain the [Debian findings](CONTAINERS.md#outstanding-advisories) in the report. Do not suppress advisories or infer a waiver.
3. Use a private release directory. Create fresh independent random 32-byte hex values for `GL114_DB_PASSWORD`, `GL114_API_PASSWORD`, `GL114_WORKER_PASSWORD` and `GL114_CLIENT_HASH_KEY` in a mode 0600 file. Set `GL114_EMBEDDING_VERSION` from the verified candidate's `corpus.version`. Use a clean process environment, the verified local Docker socket and an explicit file and project for every Compose command.

```bash
gospel114() {
  docker --host=unix:///var/run/docker.sock compose -p gospellens114 \
    --env-file "$PRIVATE_ENV" -f "$RELEASE_FILE" "$@"
}
gospel114 config --quiet
```

4. Verify the project and volume names are unused. Explicitly create `gospellens114_pgdata` with the local driver and no options. Start only `gospel114 up -d --no-build --pull never db`. Confirm the actual mount. Provision the new database only, using the [tested role and extension setup](../scripts/test_isolation.py) as a reference. Use vector and pgcrypto, a separate builder owner, restricted gospel_api and gospel_worker logins, and no public schema creation or cross-database access. Restore the corrected public schema transactionally with exit-on-error and preserve the grants. Never feed production data to the test harness.
5. Verify the non-synthetic ready manifest, 4,684 sources, matching real 1,536-dimensional embeddings and map IDs, all 114 Thomas fingerprints and separate runtime privileges. Test API readiness and web locally with one-off candidate containers without published ports, then remove only those probes. No model calls. Keep the existing site serving throughout staging.

## Switch and verify

- Reconfirm resource margins and port ownership. Stop only the recorded old Gospel Lens worker, web and API by ID, allowing in-flight jobs to finish. Leave the old database alone. Run `gospel114 up -d --no-build --pull never --no-deps api web worker`. Never use project-wide teardown, orphan removal, pruning or global reloads.
- Verify effective limits, mounts, private Postgres and loopback ports. Require healthy containers, local API `/ready` on 8010, the public Gospel Lens page, and exactly 114 distinct Thomas labels at `/api/v1/map?tradition=thomas`. Check nodes 109 (hidden treasure) and 114 in both languages. Confirm disabled providers, zero budgets and an idle worker. Reflect and map search remain unavailable. A missing Daily returns 404 until an edition is published.
- Watch host and neighbor metrics through recovery. For ambiguity, insufficient capacity or a concrete safety issue before switching, leave the original app serving and report the specific problem. For failure during or after switching, stop only the candidate containers, return the ports to the recorded original app containers against the untouched original database and verify recovery. Preserve both volumes and any later writes. Never restore over the old database. Report the actual live state and any unresolved risk.

## Backup only when requested

For a new backup request, verify a dedicated database, available capacity and a private owner-controlled encryption destination first. Stream one bounded single-database custom-format [pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) over verified SSH directly into authenticated encryption with pipe failure checking. Keep the ciphertext outside Git. Verify its digest and decrypt into a fresh [isolated restore](https://www.postgresql.org/docs/16/app-pgrestore.html) off-host on encrypted storage with networking, providers and jobs disabled. Match versions, roles, extensions, grants, counts and archive dates. A faithful old backup can contain the 57 damaged sayings. Never use it to populate the corrected database.
