# Gospel Lens | Repair the Thomas corpus before release

**Hold [PR #1](https://github.com/Phytys/gospel_news/pull/1) and production changes.** The new parser fixes future imports. Existing rows, commentary, vectors and map points need a separate repair. Move the first audit ahead of a merge or application restart. The immediate operational priority is to prevent further misattributions. A separately authorised containment step could pause Gospel Lens generation and temporarily hide affected readings with a correction notice. Leave other hub apps running.

## What the evidence supports

The production report describes 57 odd labels and no even labels. I compared the [old importer](https://github.com/Phytys/gospel_news/blob/9f627cb/apps/api/app/ingest_pipeline.py) and [PR parser](https://github.com/Phytys/gospel_news/blob/d3b549a/apps/api/app/ingest_pipeline.py) against the same saved [Mattison edition](https://www.luminescence-llc.net/gospels/thomas). I have not examined the production database.

| Offline result | Consequence |
|---|---|
| All 57 old titles include their own odd saying's text. | Replacing only the label leaves a misleading title. |
| 56 old bodies equal the next complete heading and text after whitespace normalization. | Verify each match on the backup. Preserve the UUID for the actual passage when the evidence agrees. |
| The row labeled 113 has 2,423 characters. The heading and body of 114 occupy the first 303. | The rest includes the colophon and translation notes. Require a human decision for this row and every reading linked to it. |
| The [old Daily prompt](https://github.com/Phytys/gospel_news/blob/9f627cb/apps/api/app/services/daily_service.py#L69-L86) supplied the reference and up to 900 characters of text, omitting the title. Rows 63 and 113 exceed that limit. | Prioritize those readings, then check every affected public commentary. The conflicting reference alone makes automatic correction unsafe. |
| The replacement parser produced 114 distinct bodies in order. | This is the comparison set. Pin and review the edition before any change. |

For example, the old row labeled 109 contains the heading and text of 110 about renouncing riches. The actual 109 is about hidden treasure in a field. Simply putting the correct 109 text under that UUID would attach earlier reflections about renunciation to another story.

## First checkpoint on an isolated restore

1. From the running Gospel Lens containers, record the Compose project and working directory labels, DB name, actual mount backing `/var/lib/postgresql/data`, PostgreSQL and pgvector versions, image digests, restart policy and loopback ports. Verify them against this app's nginx upstream. Securely retain the previous configuration. Keep secrets out of reports.
2. Take an encrypted, access-controlled custom-format `pg_dump` of the Gospel Lens DB. Capture the information needed to restore its roles and extensions. For a volume backup, take a consistent snapshot of **only its confirmed volume**, using a supported PostgreSQL backup method or a clean shutdown of this DB. Never copy a running data directory with rsync. Verify checksums and rehearse a restore on isolated PostgreSQL 16 with pgvector and no app or scheduler running.
3. From the repository root, run the companion [Thomas-preflight.sql](Thomas-preflight.sql) with a read-only role. The example assumes a local service entry named `gospel_restore_readonly` pointing only at the isolated restore. The report needs the application's public tables and pgvector in public.

```sh
psql -X --dbname='service=gospel_restore_readonly' --file=docs/Thomas-preflight.sql
```

The script uses a repeatable, read-only snapshot and rolls back. It outputs counts and public reference numbers. Successful execution only means the report ran. Compare the old signatures, inactive and duplicate rows, dependent records, embedding configuration and map coverage. Investigate any unknown title, changed source, duplicate, missing link, unexpected inactive source or mismatch with the reported pattern. The SHA-256 of the saved HTML is `e779861de9f3fdb64263616ed5b3de3c3dd16114f6cb2712e5ab1c58bb85afd7`.

Run the PR's [check_thomas](https://github.com/Phytys/gospel_news/blob/d3b549a/apps/api/app/check_thomas.py) separately against the restored DB using an isolated command with its entrypoint overridden. It fetches the publisher's current edition. Resolve any difference from the pinned edition. It checks active numbers and text only. **A mismatch stops release.**

## Proposed repair requiring separate review

1. Generate a dry-run manifest with each old UUID, old number, exact title and body fingerprints, proposed target, new text checksum and decision. Require a one-to-one match to a verified complete heading and body. Never apply a blanket number offset. Record manual decisions, especially 113. Stop on unknowns, changed inputs or conflicting identifiers.
2. Keep the existing UUID attached to the passage readers actually saw where confirmed. For the example, update the existing row to clean 110 and insert clean 109 with a new UUID. If all 57 cases are confirmed this produces **57 relabelled even sayings and 57 newly inserted odd sayings**. Preassign new UUIDs once. Refresh title, text, number, book, type, reference, provenance and sort key. Review any gloss or tags. Preserve canonical sources. Require a second run to report zero changes.
3. Keep daily IDs and dates. Audit `daily_entries.thomas_source_text_id`, `daily_selection_history.thomas_id`, `user_sessions_ask.selected_thomas_id`, JSON `relations[].id`, linked `user_notes` and any `daily_supplements`. Some are outside foreign-key enforcement. Never edit private notes or send them for model review. For public readings, log the original, correction, reviewer and date. Where the argument depends on a wrong reference, rewrite with review or withhold the commentary with a clear notice. Keep unresolved dates out of translation and automatic regeneration. Recheck Swedish supplements. Bulk Daily replacement changes IDs.
4. Stage all 114 Thomas embeddings from clean bodies using the active embedding model, dimensions and version. Verify input hashes, response indices, dimensions and finite nonzero vectors. Keep canonical vectors intact. Retire incompatible old Thomas vectors from active use. Build the whole active canonical and Thomas projection off-host. Verify one finite point per active UUID. The [current map rebuild](https://github.com/Phytys/gospel_news/blob/d3b549a/apps/api/app/services/umap_rebuild.py) commits deletion of `umap_v1` before inserting replacements and can include inactive rows. Avoid it on live data.
5. After rehearsal and approval, freeze only Gospel Lens traffic and writers, stop its scheduler, take a fresh recoverable backup, and recheck all fingerprints and new archive entries. In one short, locked transaction apply the approved updates, inserts, vector replacement and staged `umap_v1` swap. Preserve other projections. Abort on any changed precondition, unexpected count or broken link. Keep external calls and UMAP computation outside this transaction.

## Release and rollback

- Require 114 active, unique numbers 1–114, all pinned titles and bodies, including 109, 110, 113 and 114. Verify both audits, archive review, stable UUIDs, canonical checksums, retrieval, direct node links, map coverage and language fallbacks. Count checks alone cannot prove vector provenance or editorial accuracy.
- Rehearse on a restored production copy before merging. Build from a reviewed, clean GitHub commit off-host. Keep the verified project, mount, localhost binds and restart policy. Replace only this app's API, worker and web when approved. Avoid the WSL working tree, deployment rsync, all initial ingest paths, admin ingest and live map rebuild.
- Keep writes closed through smoke tests. Disable both startup generation flags and leave the worker stopped. Scheduled jobs and on-demand Daily creation or translation can still write. Gate those paths separately. Restrict destructive admin routes and trust forwarded client addresses only from the known proxy. Confirm both API and worker effective settings, including `APP_ENV`, `APP_NAME`, `OPENROUTER_APP_TITLE`, `PROMPT_VERSION=v4` and all model keys.
- Before commit, abort the transaction on failure. After commit and before reopening, keep maintenance in place and restore the verified DB, previous images and environment together if needed. The old DB contains known errors, so keep affected content hidden. After writes resume, preserve a fresh snapshot and reconcile new writes before any restore. Never roll back other hub projects.
- Treat the model change as a separate experiment. Compare the reported Grok 4.3 baseline to Terra on Reflect and Terra to Sol on Daily using identical corrected candidates, strict schemas and blind English and Swedish reviews. Measure billed tokens, reasoning, failures, retries, latency and source accuracy. Archive translations use the chat model. Set a budget, limit requests and cache failures with backoff before enabling any paid archive work. An unset Daily override uses the chat model.

## Rehearsal performed here

The report ran in a network-isolated PostgreSQL 16.16 container with pgvector and a read-only role. It identified the 56 exact legacy pairs and one trailing-notes case, accepted 114 clean records, and flagged a separate fixture with bad titles, missing and duplicate numbers, broken links, a dimension mismatch and a missing map point. Both database schemas were exercised.

I also dumped and restored the synthetic legacy database, simulated a reviewed decision for 113, and injected a failure after 28 source updates. All checked row digests matched after rollback. A successful simulation kept the two sample daily IDs, history, Ask sessions, notes, canonical text and canonical vectors unchanged. The two dates resolved to 110 and 114. Vectors and coordinates were placeholders. This establishes local transaction behaviour only. Production backup, migration code, real embedding and map work, editorial review, provider evaluation and deployment remain outstanding.
