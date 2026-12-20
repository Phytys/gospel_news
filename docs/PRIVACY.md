# Reader privacy in the candidate

## What the app handles

**Reflect and map search.** When enabled, both send submitted text through OpenRouter to an embedding provider. Reflect also sends the text, language and candidate passages for generation. The app does not save reader inputs, query vectors, selected matches or answers to its database. Viewing public readings, the archive or map makes no model calls. The optional Daily worker creates public notes separately.

**Rate limits.** For accepted Ask and map queries, [the usage ledger](../apps/api/app/rate_limit.py) stores a keyed HMAC of the client IP address. This is pseudonymous. Requests from the same address can be linked while the key stays the same. Scheduled jobs record a date instead. The ledger also stores timing, outcome and reserved calls and costs. Entries leave the rolling usage counts after 24 hours. Older rows are pruned on the next accepted attempt and can remain longer when idle.

**Browser and sharing.** The app stores the language preference locally. Drafts and results stay in page memory when changing sections or language. Switching editions does not resubmit text. The [share preview](../apps/web/src/components/ShareReading.tsx) starts with the title and published readings. Readers can select the reflection, step or currently visible question separately. Generated text may reveal personal details. Sharing or copying requires confirmation. Cancelling native sharing never copies text.

## Before release

Verify provider retention, proxy addresses and logs, caches, backups, key handling, idle cleanup and reader disclosures. There is no billing integration. This review involved no production access. Public records cannot establish whether anyone uses the service or whether older databases contain private data.
