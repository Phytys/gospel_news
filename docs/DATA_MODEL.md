# Data model

Postgres 16 + pgvector.

## Core

- **source_texts** — verses, passages, sayings (UUID PK, `tradition`, `chunk_type`, `ref_label`, `text`, `theme_tags`, …)
- **text_embeddings** — one row per source text per `(embedding_model, embedding_dim, embedding_version)`
- **map_points** — UMAP x/y per source text (`projection_name` e.g. `umap_v1`)
- **daily_entries** — one shared selection per date with the original English notes
- **daily_supplements** — one row per daily ID with an English practical step, Swedish notes and generation metadata. Replacing a daily cascades to its supplement
- **user_sessions_ask** — selected references and notes, with opt-in raw text and input vector
- **users**, **user_notes**, **daily_theme_signals** — saved/journal/editorial (MVP partial)

See `apps/api/app/models.py` for columns.
