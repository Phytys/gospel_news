# Gospel Lens handoff

Start here when working in Cursor or reviewing [PR #1](https://github.com/Phytys/gospel_news/pull/1). The bilingual app, proposed data repair and optional funding pilot are separate pieces of work.

**Release hold.** The reported installation has 57 mislabelled Thomas records. The parser fix does not repair stored texts. Before any merge or deployment, follow the [Thomas repair plan](THOMAS_REPAIR.md) on an isolated restore. Avoid initial ingest, working-tree rsync and an in-place map rebuild on the shared host.

## What to read first

| Area | Work on the PR branch | Outstanding work |
|---|---|---|
| Reading experience | [Product spec](PRODUCT_SPEC.md), [design review](GOSPEL_LENS_REVIEW.md), [example reflections in both languages](samples/REFLECTIONS.md) | Check practical usefulness and natural Swedish with readers. Keep the question of meaning in the background. |
| Prompts and costs | [Prompt rules](PROMPT_RULES.md), [model comparison](GOSPEL_LENS_REVIEW.md#how-to-compare-models), [privacy](PRIVACY.md) | Compare Grok 4.3 with Terra and Sol using corrected sources. Measure billed usage, retries and quality. Bound archive translation costs. |
| Data integrity | [Thomas repair plan](THOMAS_REPAIR.md), [read-only SQL audit](Thomas-preflight.sql), [publisher comparison](../apps/api/app/check_thomas.py) | Verify a backup and every old reference. Review the exceptional final row and archived commentary. Rehearse a separate migration, embeddings, map and rollback. |
| Reader support | [Research and pilot](READER_SUPPORT.md), [four-week sample in both languages](samples/AT_THE_TABLE.md) | Test the free issue before deciding on a monthly guide. Prices are hypotheses. No payment or subscription flow is connected. |
| Implementation | [API](API_SPEC.md), [data model](DATA_MODEL.md), [local checks](../README.md#checks) | Keep production credentials and private reader data out of fixtures and logs. |

## Samples

Open the HTML files from a checkout. The Markdown versions above contain the examples as searchable text for coding agents.

- [Bilingual app demo](samples/Gospel-Lens-demo.html) uses prepared examples and an illustrative map. It makes no provider calls.
- [Reader support preview](samples/Gospel-Lens-support.html) demonstrates one-time support and a monthly guide. Keep the two PDFs alongside it for the download buttons.
- [At the table in English](samples/At-the-table-EN.pdf) and [Vid bordet in Swedish](samples/Vid-bordet-SV.pdf) are draft print editions.

## Operations

[Deployment](DEPLOYMENT.md) and [subdomain setup](SUBDOMAIN_DEPLOYMENT.md) describe infrastructure and initial setup. For an existing installation, the [repair and rollback plan](THOMAS_REPAIR.md) takes precedence. [Digest investigation](INVESTIGATION_DIGEST.md) describes a historical RSS pipeline.
