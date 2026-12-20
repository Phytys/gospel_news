# API Specification (summary)

Base path: `/api/v1`

## Public

| Method | Path | Description |
|--------|------|---------------|
| POST | `/ask` | Reflect with `text`, optional `language`, `timezone` and `save_prompt` |
| GET | `/daily` | Today’s daily (`?d=YYYY-MM-DD` optional) |
| GET | `/daily/archive` | List published dailies: `{ "entries": [ { "entry_date", "theme_label" }, ... ] }` (newest first) |
| GET | `/map` | Map points (`?tradition=canonical\|thomas\|all`) |
| GET | `/map/node/{id}` | Node detail |
| POST | `/map/query` | Nearest neighbors for arbitrary text |
| POST | `/save/session/{id}` | Mark ask session saved |

## Language and reading fields

`POST /ask` accepts `language` in JSON. `GET /daily`, `GET /daily/archive` and `GET /map/node/{id}` accept `language` as a query parameter. Choose `en` (default) or `sv`. Use `?d=YYYY-MM-DD&language=sv` for a specific date. Unrecognised values return 422.

- Ask returns the requested edition at the top level and an `alternate` edition for instant switching. Both contain the same IDs. The session ID is shared.
- Daily preserves the original selected pair. Legacy entries get cached Swedish notes on their first Swedish request when possible. The top-level `language` identifies the actual language of the notes, including an English fallback on provider failure.
- Each primary text has its own `language` and `source_translation`. Thomas remains in English. A missing verse or unmatched range in Svenska 1917 falls back to the full English passage.
- `practical_step_ai_assisted` is optional for older entries. Existing AI note fields remain available.
- The base map keeps language-neutral IDs, coordinates and English previews. Fetch the node for the complete reading. Archive and map requests do not create new model interpretations.

## Admin (header `X-Admin-Token`)

| Method | Path | Description |
|--------|------|---------------|
| POST | `/admin/ingest-texts` | Full WEB + Thomas ingest + embeddings |
| POST | `/admin/rebuild-map` | Recompute UMAP `map_points` |
| POST | `/admin/generate-daily` | Generate daily (`?d=` optional). `?replace=true` replaces the edition and its supplement in one transaction after validation. |

OpenAPI: `/docs` on the API service.
