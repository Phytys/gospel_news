# Digest Investigation — Why 0 Entries on First Run?

> **Historical evidence only.** An older RSS pipeline eventually retrieved 34 candidates from 10 sources and displayed three digest entries. This observation says nothing about current availability. Use the [Cursor task](CURSOR_PROMPT.md) for Gospel Lens. No production ingest, server access or service changes are authorized.

## Why the First Manual Run Returned 0 Entries

**Most likely:** The manual `run_digest` we ran immediately after deploy completed the loop but added 0 entries because:

1. **Session / commit timing** — New `NewsItem` rows are inserted and committed, then `recent_items` is queried. In some edge cases the query might not yet see the newly committed rows in the same session.

2. **RSS fetch from container** — The first run may have had network issues (DNS, firewall, or RSS feed timeouts) so `fetch_rss_candidates` returned an empty list. No candidates → no new items → empty `recent_items` → 0 entries.

3. **Worker ran first** — The worker is scheduled for 06:30 SGT. If it ran before our manual run and already created 3 entries, our manual run would have seen `existing_ranks >= stories_per_day` and returned early without adding more. But the output was "0 entries", so the digest object itself had 0 entries at that moment.

**Conclusion:** The most plausible explanation is that on the first run, `recent_items` was empty (e.g. RSS fetch failed or returned nothing from inside the container at that moment). Later runs (including the worker) succeeded.

## Fix Applied: Strong's Numbers in Scripture Text

The eBible `eng-web_usfm.zip` includes Strong's concordance markup like `|strong="G2400"` in the text. This was showing up in the UI.

**Fix:** Added a regex in `_clean_usfm()` to strip `|strong="..."` patterns before storing.

The old production ingest instructions have been retired. Check markup cleanup in a disposable local fixture when validating the new corpus.
