# API Specification (summary)

These routes describe the reviewed PR at `e42fcd2` under `/api/v1`. See the [release blockers](SECURITY_REVIEW.md). Payment and subscription routes are still proposals.

## Public

| Method | Path | Description |
|--------|------|---------------|
| POST | `/ask` | Reflect with `text`, optional `language`, `timezone` and `save_prompt` |
| GET | `/daily` | Today’s daily (`?d=YYYY-MM-DD` optional) |
| GET | `/daily/archive` | List published dailies: `{ "entries": [ { "entry_date", "theme_label" }, ... ] }` (newest first) |
| GET | `/map` | Map points (`?tradition=canonical\|thomas\|all`) |
| GET | `/map/node/{id}` | Node detail |
| POST | `/map/query` | Nearest neighbors for arbitrary text |
| POST | `/save/session/{id}` | Marks a session saved by UUID without an ownership check. Remove or secure before release. |

## Language and reading fields

`POST /ask` accepts `language` in JSON. `GET /daily`, `GET /daily/archive` and `GET /map/node/{id}` accept `language` as a query parameter. Choose `en` (default) or `sv`. Use `?d=YYYY-MM-DD&language=sv` for a specific date. Unrecognised values return 422.

- Ask returns the requested edition at the top level and an `alternate` edition for instant switching. Both contain the same IDs. The session ID is shared.
- Daily can generate missing entries for today or tomorrow even with both startup flags disabled. Failed translations can retry on later reads. Daily preserves the original selected pair. Legacy entries get cached Swedish notes on their first Swedish request when possible. The top-level `language` identifies the actual language of the notes, including an English fallback on provider failure.
- Each primary text has its own `language` and `source_translation`. Thomas remains in English. A missing verse or unmatched range in Svenska 1917 falls back to the full English passage.
- `practical_step_ai_assisted` is optional for older entries. Existing AI note fields remain available.
- The base map keeps language-neutral IDs, coordinates and English previews. Fetch the node for the complete reading. The archive list and map display use existing data. The separate map query route can incur embedding costs.

## Existing administration routes

These operations currently require only the configured `X-Admin-Token`. Ingest can delete and commit source rows before rebuilding. Do not invoke these operations on the shared installation. The [Cursor task](CURSOR_PROMPT.md) moves maintenance out of the HTTP service.

| Method | Path | Description |
|--------|------|---------------|
| POST | `/admin/ingest-texts` | Full WEB + Thomas ingest + embeddings |
| POST | `/admin/rebuild-map` | Recompute UMAP `map_points` |
| POST | `/admin/generate-daily` | Generate daily (`?d=` optional). `?replace=true` replaces the edition and its supplement in one transaction after validation. |

OpenAPI: `/docs` on the API service.
