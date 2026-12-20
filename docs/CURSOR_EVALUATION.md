# Bilingual writing comparison

**Complete.** The authorized evaluation used all 16 writing requests. Do not repeat the run. See the [operations guide](CURSOR_PREFLIGHT.md) for a requested switch.

| Feature | Default for English and Swedish | Why it was chosen |
|---|---|---|
| Reflect | `openai/gpt-5.6-terra` | Terra respected the reader’s right to avoid unsafe contact. It gave a grieving reader words to use and acknowledged the practical need behind rent anxiety. |
| Daily | `openai/gpt-5.6-sol` | Sol connected grief to Mary weeping at the tomb. On forgiveness it named the harm while allowing a boundary to remain. One reading serves everyone. |

Each request produces both language editions. The operator reported natural contemporary Swedish across all three models. Grok 4.3 cost less, but its guidance sometimes leaned toward renewed contact. In both languages it blurred the distinction between the disciple Thomas in John and the Gospel of Thomas. The evidence supports the same choice per feature across languages.

## Scope and cost

Cursor used the [recovered export](VERIFICATION.md#provider-attempts-and-recovery) with the runner at `dc930bd`. The operator reported that all 16 responses matched the requested models and passed schema validation with no automated review flags. One agent reviewed the mixed cards before revealing model names. It assessed English and Swedish separately for accuracy, specificity, respect, practicality and natural language. The [six personal scenarios](GOSPEL_LENS_REVIEW.md#how-to-compare-models) and two Daily themes were synthetic. Human reader feedback is still outstanding.

| Model | Requests | Reported writing cost |
|---|---:|---:|
| GPT-5.6 Terra | 6 Reflect | $0.15395100 |
| GPT-5.6 Sol | 2 Daily | $0.12322750 |
| Grok 4.3 | 8 matched comparisons | $0.08349730 |
| **Total** | **16** | **$0.36067580** |

Including the earlier embedding attempts, reported spend was $0.38860097. These costs describe this sample only. Raw responses, private logs and credentials stay outside Git. See [configuration](../README.md#upgrading-an-existing-installation) for overrides and [verification](VERIFICATION.md) for the offline tests.
