# Gospel Lens handoff

**For inventory, backup or a requested cutover**, start with [Gospel Lens on the shared VPS](CURSOR_PREFLIGHT.md). For local code changes, use the [development prompt](CURSOR_PROMPT.md) on [PR #1](https://github.com/Phytys/gospel_news/pull/1).

The [new stack](../infrastructure/gospellens114.compose.yml) uses a separate database. Preserve the existing project, original volume and encrypted backup. Keep PR #1 unmerged and generation off.

## What to read first

The [bilingual comparison](CURSOR_EVALUATION.md) is complete. Reflect uses Terra and Daily uses Sol in both languages. Provider work remains disabled by default.

The [verification record](VERIFICATION.md) links to the executable checks, model inputs, candidate rankings, container advisory inventory and measured backup rehearsal.

| Area | Work on the PR branch | Outstanding work |
|---|---|---|
| Security | [PR review and regression cases](SECURITY_REVIEW.md), [isolation checks](DEPLOYMENT.md), [shared domain](SUBDOMAIN_DEPLOYMENT.md) | Verify [container limits](CONTAINERS.md), outbound controls and host capacity independently. Payments remain separate. |
| Reading experience | [Product spec](PRODUCT_SPEC.md), [design review](GOSPEL_LENS_REVIEW.md), [example reflections in both languages](samples/REFLECTIONS.md) | Check practical usefulness and natural Swedish with readers. Keep the question of meaning in the background. |
| Prompts and costs | [Prompt rules](PROMPT_RULES.md), [model comparison](GOSPEL_LENS_REVIEW.md#how-to-compare-models), [privacy](PRIVACY.md) | Check the selected models with human readers and monitor costs if enabled. Keep archive reads free of provider work. |
| Data integrity | [Thomas investigation](THOMAS_REPAIR.md), [read-only SQL audit](Thomas-preflight.sql), [publisher comparison](../apps/api/app/check_thomas.py) (offline snapshot only) | Verify a clean build, fresh embeddings, the complete map, isolation from other apps and rollback. Exclude old readings and sessions. |
| Reader support | [Research and pilot](READER_SUPPORT.md), [four-week sample in both languages](samples/AT_THE_TABLE.md) | Test the free issue before deciding on a monthly guide. Prices are hypotheses. No payment or subscription flow is connected. |
| Implementation | [API](API_SPEC.md), [data model](DATA_MODEL.md), [local checks](../README.md#checks) | Keep production credentials and private reader data out of fixtures and logs. |

## Samples

Open the HTML files from a checkout. The Markdown versions above contain the examples as searchable text for coding agents.

- [Bilingual app demo](samples/Gospel-Lens-demo.html) uses prepared examples and an illustrative map. It makes no provider calls.
- [Reader support preview](samples/Gospel-Lens-support.html) demonstrates one-time support and a monthly guide. Keep the two PDFs alongside it for the download buttons.
- [At the table in English](samples/At-the-table-EN.pdf) and [Vid bordet in Swedish](samples/Vid-bordet-SV.pdf) are draft print editions.

## Operations

See the [operations guide](CURSOR_PREFLIGHT.md) and [release safeguards](DEPLOYMENT.md#future-release-checklist). The [digest investigation](INVESTIGATION_DIGEST.md) describes an obsolete RSS pipeline.
