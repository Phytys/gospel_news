# Reader privacy

## Behavior of the reviewed PR at `e42fcd2`

**Reflect.** The app sends submitted text to OpenRouter for embedding and generation, including delivery to the applicable model providers. The app does not set provider retention policies. The browser sends `save_prompt: false`. In that mode the app stores neither the raw prompt nor its input vector in PostgreSQL. The API still saves a session with selected IDs, relations, themes, and generated commentary and questions in the requested language. Those fields may reveal personal information. A direct API caller using `save_prompt: true` also stores the input and embedding. Older records are unchanged.

**Language.** The web app stores the selected language on this device. A draft stays in component memory while switching tabs and languages. Switching a completed answer uses the other edition already in memory. It does not submit the reader's text again.

**Sharing.** The button includes published readings, the main reflection, the suggested step and all questions, even when only one question is visible. Without native sharing the button copies the text to the clipboard. A generated note may contain personal information. The share action excludes the input, session ID and provider metadata. Cancelling native sharing leaves the clipboard unchanged.

**Public daily readings.** Older entries can send their published English commentary to the provider to prepare Swedish notes on first request. Failed translations may retry on later reads. Private Ask sessions are separate.

## Required before release

The [Cursor task](CURSOR_PROMPT.md) requires ephemeral anonymous reflections by default. Remove UUID-only saves or enforce authenticated ownership and explicit consent. Share published passages by default and let the reader preview and explicitly include private material before sending or copying. Keep prompts, derived notes, private links and sensitive errors out of shared caches, analytics and logs. Keep billing and reading identities separate.

Verify actual retention and deletion behavior, including backups and provider policies, before publishing a reader notice. The [security review](SECURITY_REVIEW.md) tracks these changes as outstanding.
