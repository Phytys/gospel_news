# Gospel Lens candidate API

`GET /health` checks liveness. `GET /ready` also checks the corpus manifest and maintenance state. Both return `{"ok":true}` on success. All [reader routes](../apps/api/app/routers/v1.py) require readiness and default to the prefix `/api/v1`.

| Method and path | Request and result |
| --- | --- |
| `POST /ask` | JSON `text` (nonblank, up to 4,000 characters by default), optional `language`. Returns both editions with matching source IDs, the requested one first and the other in `alternate`. No session ID. Rejects extra fields including `save_prompt`. |
| `GET /daily` | Optional `d=YYYY-MM-DD` (default today in the editorial timezone) and `language`. Returns a published pair and notes. Missing dates return 404. |
| `GET /daily/archive` | Optional `language`. Returns `entries` with `entry_date` and `theme_label`, newest first. |
| `GET /map` | Optional `tradition` of `canonical`, `thomas` or `all`. Returns `umap_v1` points with English previews. |
| `GET /map/node/{id}` | Source UUID and optional `language`. Returns the full reading and map position. |
| `POST /map/query` | JSON `text` (nonblank, ≤2,000 characters). Returns up to three canonical and two Thomas matches in `nearest`. |

Use `en` (default) or `sv` in the Ask body or supported GET query. Daily reports the notes’ actual `language`, falling back to English if stored Swedish notes are unavailable. Each passage reports its own `language` and `source_translation`. Incomplete Svenska 1917 ranges fall back to the full English passage. Thomas remains in English.

GETs never generate or translate. POSTs require enabled providers (off by default), JSON, a declared length ≤32,768 bytes and an allowed Origin if supplied. Quota refusals return 429. Disabled providers and failed readiness return 503. See [privacy](PRIVACY.md) for rate tracking. No HTTP administration, session saving, billing or interactive API docs are exposed.
