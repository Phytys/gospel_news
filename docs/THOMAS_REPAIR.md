# Gospel Lens | Thomas investigation and historical migration plan

> **Historical plan.** The owner chose a [clean pre-launch build](CURSOR_PROMPT.md) for [PR #1](https://github.com/Phytys/gospel_news/pull/1). Use the evidence and read-only checks below as background. Skip the in-place migration, UUID remapping and archive review workflow. Preserve the existing database and volume. No merge, deployment or access to the shared VPS is authorized.

## What the evidence supports

The production report describes 57 odd labels and no even labels. I compared the [old importer](https://github.com/Phytys/gospel_news/blob/9f627cb/apps/api/app/ingest_pipeline.py) and [PR parser](https://github.com/Phytys/gospel_news/blob/d3b549a/apps/api/app/ingest_pipeline.py) against the same saved [Mattison edition](https://www.luminescence-llc.net/gospels/thomas). I have not examined the production database.

| Offline result | Implication for the superseded in-place proposal |
|---|---|
| All 57 old titles include their own odd saying's text. | Replacing only the label leaves a misleading title. |
| 56 old bodies equal the next complete heading and text after whitespace normalization. | Verify each match on the backup. Preserve the UUID for the actual passage when the evidence agrees. |
| The row labeled 113 has 2,423 characters. The heading and body of 114 occupy the first 303. | The rest includes the colophon and translation notes. Require a human decision for this row and every reading linked to it. |
| The [old Daily prompt](https://github.com/Phytys/gospel_news/blob/9f627cb/apps/api/app/services/daily_service.py#L69-L86) supplied the reference and up to 900 characters of text, omitting the title. Rows 63 and 113 exceed that limit. | Prioritize those readings, then check every affected public commentary. The conflicting reference alone makes automatic correction unsafe. |
| The replacement parser produced 114 distinct bodies in order. | This is the comparison set. Pin and review the edition before any change. |

For example, the old row labeled 109 contains the heading and text of 110 about renouncing riches. The actual 109 is about hidden treasure in a field. Simply putting the correct 109 text under that UUID would attach earlier reflections about renunciation to another story.

## Offline reference for the current task

Use the [reconstructed fixture](../tests/fixtures/Thomas-parser-fixture.html) and the [Cursor regression instructions](CURSOR_PROMPT.md). The publisher HTML used for the earlier investigation had SHA-256 `e779861de9f3fdb64263616ed5b3de3c3dd16114f6cb2712e5ab1c58bb85afd7`. The reconstructed test page has a different file digest and synthetic trailing notes. It reproduces all 114 clean fingerprints and 56 exact legacy pairs. It cannot certify release inputs.

The [SQL report](Thomas-preflight.sql) uses a repeatable, read-only snapshot and rolls back. Use it only with a verified disposable local target, compatible schema and read-only role. Compare counts, exact signatures, inactive and duplicate records, dependencies, embeddings and map coverage. Success means only that the report ran. The [source audit](../apps/api/app/check_thomas.py) reads local files. The [candidate rehearsal](CANDIDATE.md) checks persisted rows separately. The historical SQL expects old session and note tables that are absent in the new schema.

The [earlier in-place proposal](https://github.com/Phytys/gospel_news/blob/e42fcd2bdf2e627c828d539be6d2d98bd884f98f/docs/THOMAS_REPAIR.md) is archived for context. The owner selected a new database for this pre-launch build. Skip migration and archive review. Preserve the existing database and leave affected readings unavailable during any rollback. The [future release checklist](DEPLOYMENT.md#future-release-checklist) governs any separately authorized operational work.

## Rehearsal performed here

The report ran in a network-isolated PostgreSQL 16.16 container with pgvector and a read-only role. It identified the 56 exact legacy pairs and one trailing-notes case, accepted 114 clean records, and flagged a separate fixture with bad titles, missing and duplicate numbers, broken links, a dimension mismatch and a missing map point. Both database schemas were exercised.

I also dumped and restored the synthetic legacy database, simulated a reviewed decision for 113, and injected a failure after 28 source updates. All checked row digests matched after rollback. A successful simulation kept the two sample daily IDs, history, Ask sessions, notes, canonical text and canonical vectors unchanged. The two dates resolved to 110 and 114. Vectors and coordinates were placeholders. This establishes local transaction behaviour only. This historical rehearsal does not demonstrate readiness of a fresh candidate, a real recovery or the shared host.
