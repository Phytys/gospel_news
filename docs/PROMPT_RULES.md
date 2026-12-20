# Prompt rules

1. **No generated scripture** — models select only IDs from retrieved candidates; UI text comes from `source_texts`.
2. **No first-person Jesus** — enforced in system prompts (`prompts_messages.py`).
3. **Thomas** — always treated as noncanonical in UX copy.
4. **Relation labels** — `Resonates with` | `Deepens` | `Contrasts with` | `Grounds`.
5. **JSON-only** outputs for Ask/Daily selection; Pydantic validation in `prompts_contracts.py`.

## Versions

- **v1** — Initial Ask/Daily JSON prompts.
- **v2** — Warmer, plainer user-facing language; shorter, gentler reflection questions; clearer separation between source-specific notes and side-by-side interpretation.
- **v3** — Keeps the v2 warmth while restoring a stronger Gospel lens: invitation, warning, reversal, hope, cost, mercy, joy, rest, and spiritual tension where the texts support it.

Refine prompts here as `PROMPT_VERSION` increments.
