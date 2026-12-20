# Gospel Lens handoff

**Start with the [Cursor implementation prompt](CURSOR_PROMPT.md)** on the `codex/gospel-lens-bilingual` branch of [PR #1](https://github.com/Phytys/gospel_news/pull/1). The [offline Thomas fixture](../tests/fixtures/Thomas-parser-fixture.html) is included in this repository.

**Release hold.** The owner chose a separate [clean candidate](CANDIDATE.md). Actual readership and retention needs are unverified. Leave the old database and volume intact. The implementation task does not authorize a merge, deployment, payment activation or VPS access.

## What to read first

Use [Cursor’s offline recovery instructions](CURSOR_EVALUATION.md) with the existing embedding export. Only a separately authorized writing comparison needs a dedicated test key. The app’s runtime keys and the shared VPS stay untouched.

The [verification record](VERIFICATION.md) links to the executable checks, model inputs, candidate rankings, container advisory inventory and measured backup rehearsal. Production checks require separate authorization.

| Area | Work on the PR branch | Outstanding work |
|---|---|---|
| Security | [PR review and regression cases](SECURITY_REVIEW.md), [isolation checks](DEPLOYMENT.md), [shared domain](SUBDOMAIN_DEPLOYMENT.md) | Verify [container limits](CONTAINERS.md), outbound controls and host capacity independently. Payments remain separate. |
| Reading experience | [Product spec](PRODUCT_SPEC.md), [design review](GOSPEL_LENS_REVIEW.md), [example reflections in both languages](samples/REFLECTIONS.md) | Check practical usefulness and natural Swedish with readers. Keep the question of meaning in the background. |
| Prompts and costs | [Prompt rules](PROMPT_RULES.md), [model comparison](GOSPEL_LENS_REVIEW.md#how-to-compare-models), [privacy](PRIVACY.md) | Compare Grok 4.3 with Terra and Sol using corrected sources. Measure billed usage, retries and quality. Keep archive reads free of provider work. |
| Data integrity | [Thomas investigation](THOMAS_REPAIR.md), [read-only SQL audit](Thomas-preflight.sql), [publisher comparison](../apps/api/app/check_thomas.py) (offline snapshot only) | Verify a clean build, fresh embeddings, the complete map, isolation from other apps and rollback. Exclude old readings and sessions. |
| Reader support | [Research and pilot](READER_SUPPORT.md), [four-week sample in both languages](samples/AT_THE_TABLE.md) | Test the free issue before deciding on a monthly guide. Prices are hypotheses. No payment or subscription flow is connected. |
| Implementation | [API](API_SPEC.md), [data model](DATA_MODEL.md), [local checks](../README.md#checks) | Keep production credentials and private reader data out of fixtures and logs. |

## Samples

Open the HTML files from a checkout. The Markdown versions above contain the examples as searchable text for coding agents.

- [Bilingual app demo](samples/Gospel-Lens-demo.html) uses prepared examples and an illustrative map. It makes no provider calls.
- [Reader support preview](samples/Gospel-Lens-support.html) demonstrates one-time support and a monthly guide. Keep the two PDFs alongside it for the download buttons.
- [At the table in English](samples/At-the-table-EN.pdf) and [Vid bordet in Swedish](samples/Vid-bordet-SV.pdf) are draft print editions.

## Operations

Use the [Cursor task](CURSOR_PROMPT.md) for local work. The [future release checklist](DEPLOYMENT.md#future-release-checklist) requires separate owner authorization and verified host capacity. The [digest investigation](INVESTIGATION_DIGEST.md) describes an obsolete RSS pipeline.
