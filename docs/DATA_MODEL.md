# Candidate data model

The [offline builder](../apps/api/app/candidate.py) targets a separate empty PostgreSQL database with pgvector. Neither runtime service creates tables. See the [schema](../apps/api/app/models.py).

## Corpus

- `source_texts` identifies each reading by UUID and preserves its reference, translation and text. The candidate expects 3,778 World English Bible verses, 792 canonical passages and all 114 Thomas sayings.
- `text_embeddings` records the source input digest and a vector keyed by source, model, dimension and version. `map_points` stores coordinates per source and projection. Verification requires a matching embedding and a finite `umap_v1` point for each source.
- `corpus` records the verified revision. Runtime [readiness checks](../apps/api/app/db.py) inspect the manifest’s ready flag, schema version, count of 4,684 and embedding configuration. Synthetic data is restricted to tests. Changes to the three source, embedding or map tables invalidate readiness. The manifest check does not repeat full verification.

## Publication and provider usage

The enabled worker rechecks its lease and corpus revision before committing three records together. It skips existing dates, including unpublished ones.

- `daily_entries` holds one canonical and Thomas pair per date, English notes, publication status and generation metadata.
- `daily_supplements` holds Swedish notes, an optional English step and generation metadata per entry.
- `daily_selection_history` tracks selections to reduce repeats.

`provider_attempts` tracks leases and usage reservations across API and worker processes. See [retention and client identifiers](PRIVACY.md).

This schema has no reader accounts, saved Ask sessions or billing records. Building it neither migrates the old archive nor deletes legacy data.
