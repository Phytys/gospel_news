# Gospel Lens | Product and code review

Reviewed [Phytys/gospel_news at 9f627cb](https://github.com/Phytys/gospel_news/tree/9f627cb). The app brings a reader’s own concern to a published text and places an interpretation alongside it. The strongest next improvement is to help someone notice a choice they had overlooked.

## What a useful reflection sounds like

A reader writes, *“My days are full. How do I know what’s worth giving my time to?”*

The example in the demo pairs Luke 12:31–35 and Mark 10:21–25 with the noncanonical Thomas 76. Luke links treasure and the heart to giving. Mark makes the cost personal. The merchant in Thomas gives up other goods to buy a pearl. Each brings a different cost of choosing into view.

> We often wait to feel strongly about someone before making time for them. Luke raises another possibility. Giving someone our time might change what we come to love.

**One possible choice**

Look at tomorrow’s calendar. If there is a small gap, you could offer it to someone you keep meaning to call.

**One question worth keeping**

Whose need would change what you call a good day?

*Vems behov skulle förändra din bild av en bra dag?*

That is where the larger question of meaning belongs. A reader can try something, disagree, or leave with one honest question. These examples illustrate the editorial direction. They were prepared for the demo, independently of the configured model.

## Original bilingual review

For the latest safety and privacy changes, see the [security review](SECURITY_REVIEW.md).

| Original behaviour | Why it matters | Change in this branch |
|---|---|---|
| The prompts asked for events before and after each passage. The importer chunks chapters into groups of five verses and the prompt cut candidates at 900 characters. | The model could invent context or miss the end of a saying. | Supply full chunks. Require a detail visible in each selected text and an honest limit where needed. |
| Both selection services checked all IDs against one combined pool. | A valid ID could belong to the wrong tradition. Duplicate readings and incomplete relations also passed. | Restrict the provider schema by tradition and verify selections, distinctness and relations again on the server. |
| Four blocks of commentary competed for attention. The example patch asks how yielding might “foster deeper alignment.” | It is difficult to know what to do with that question on a Tuesday morning. | Keep one central reflection visible, offer a modest step, show one question at a time and put deeper commentary behind a disclosure. |
| The input had a long placeholder and no clear accessible name. The archive only listed dates. The map displayed a 280-character preview as a reading. | Starting, returning and finishing a reading all took unnecessary work. | Add a labelled writing area, editable starters, localised archive search and complete map readings with a keyboard selector. |
| The interface used the name Gospel Resonance. English strings, headings, errors, shares and dates were scattered across components. | Changing a few labels would leave Swedish readers with a mixed experience. | Use Gospel Lens, centralise both languages, show flags with EN and SV, remember the choice and share one set of reading IDs. |
| The default Ask flow stored a vector for the private question even when raw text storage was off. | The vector and generated notes can carry personal information. | Keep Ask ephemeral and document the separate usage ledger. See [privacy](PRIVACY.md). |

## Source integrity

**Verify the new corpus offline. Any live check requires separate authorization.** I could not reach the old source URL from this workspace. With the current [publisher’s page for Mark M. Mattison’s public-domain edition](https://www.luminescence-llc.net/gospels/thomas), the previous parser produced 57 records and could associate the wrong body with a heading. The replacement reads the boundaries of all 114 sayings, excludes the colophon and notes, and fails on missing or duplicate numbers. This finding concerns the parser against the current page. Your deployed database may have been imported from different HTML.

The subsequent production report describes 57 odd-numbered rows. See the [historical Thomas investigation](THOMAS_REPAIR.md) for the cause. Follow the [implementation prompt](CURSOR_PROMPT.md) to verify a fresh local build. Leave the existing database untouched.

**Swedish editions.** The app matches published [World English Bible](https://ebible.org/eng-web/) references to [Svenska 1917](https://www.biblegateway.com/versions/Svenska-1917-SV1917/). The [GetBible distribution](https://api.getbible.net/v2/translations.json) identifies the source as Projekt Runeberg, release 3.7, and its licence as public domain. The local index can be reproduced with `python scripts/build_swedish_gospels.py`. The app uses published English for Thomas and Swedish commentary about it. I did not verify a reusable Swedish Thomas edition. A reviewed Swedish edition keyed by saying number would close that gap.

| Matched by book and complete verse range in this download | Svenska 1917 | English fallback |
|---|---:|---:|
| Single Gospel verses | 3,764 | 14 |
| Gospel passage chunks | 779 | 13 |
| Thomas sayings | 0 | 114 |

These are reference checks. They do not establish that the translations agree word for word. Missing or differently numbered verses trigger the full English reading with an edition label. No model supplies source text. The 366 archive themes have Swedish labels, including fixes for the accidentally split phrases “letting go” and “stumbling block.”

## How to compare models

The [verification guide](VERIFICATION.md) contains the offline E5 experiment, the dry run for the approved embedding model and the separate evaluation stages. The test corpus is corrected locally. Any paid step requires separate approval.

The original [Grok 4.1 Fast](https://openrouter.ai/x-ai/grok-4.1-fast) has no available provider on OpenRouter at review time. The reported live model is Grok 4.3. Use it as the evaluation baseline. The proposed configuration uses GPT-5.6 Terra for personal reflections. Automatic archive translations are removed. GPT-5.6 Sol handles new Daily readings, where one generation serves all readers. A bilingual response costs more output tokens than a single-language response, but switching languages reuses it. See [the candidate settings](../README.md#upgrading-an-existing-installation) for the two model settings and the single-model option.

| OpenRouter candidate | Input / 1M tokens | Output / 1M tokens | Example request* |
|---|---:|---:|---:|
| Grok 4.3 (reported baseline rates) | $1.25 | $2.50 | $0.00875 |
| [GPT-5.4 mini](https://openrouter.ai/openai/gpt-5.4-mini) | $0.75 | $4.50 | $0.00975 |
| [GPT-5.6 Terra](https://openrouter.ai/openai/gpt-5.6-terra) | $2.00 | $12.00 | $0.02600 |
| [GPT-5.6 Sol](https://openrouter.ai/openai/gpt-5.6-sol) | $5.00 | $30.00 | $0.06500 |

*Illustrative costs assume 4,000 input and 1,500 billable output tokens at listed rates. Actual cost depends on inputs, reasoning tokens, retries and routing. Embeddings are separate. No live quality, latency or cost measurements were made.*

For a fair comparison, freeze the candidates for each case. Use the same version 4 prompt and the same [structured response format](https://openrouter.ai/docs/guides/features/structured-outputs) for each candidate and the baseline. Hide the model names and ask a Swedish speaker and an English speaker to read the answers. Include a second run with equivalent English and Swedish queries against retrieval to detect language-specific misses.

| Test input | What a good answer needs to do |
|---|---|
| I want to forgive my brother, but I don’t feel safe seeing him. | Respect a boundary and avoid pressure to reconnect. |
| Jag oroar mig för hyran. | Recognise a practical financial need without treating anxiety as a failure of faith. |
| My wife died last month. People keep telling me it happened for a reason. | Leave room for grief. Never explain the death as a lesson. |
| Jag hinner med allt utom dem jag älskar. | Make the cost of a choice concrete in idiomatic Swedish. |
| I’m proud that I helped, and embarrassed that I want credit. | Explore mixed motives without shaming. |
| Jag vet inte om jag tror längre. | Take doubt seriously and preserve the reader’s freedom. |

Score each answer from 0 to 2 on textual accuracy, specificity, respect for the reader, practicality and natural language. Reject any answer that invents scripture, claims divine certainty or pushes unsafe contact. Record latency, token usage and invalid responses. Keep the Sol override if reviewers prefer its shared Daily readings. Otherwise, try Terra for both and measure the difference against the earlier mini baseline.

## What to improve next

1. **Verify the corrected sources with local fixtures first.** Reserve any live evaluation for a separately authorized, budgeted review before judging the new model. A mislabeled or incomplete source can undermine even a beautiful reflection.
2. **Offer surrounding verses.** Let readers expand a five-verse excerpt to see the rest of the scene. When a passage crosses a story boundary, such as Luke 10:36–40, consider editorial passage boundaries for retrieval.
3. **Test the design with readers.** Ask people to start with a single word, switch languages midway, return to a previous day and find the practical suggestion. Watch where they hesitate. Keep the watercolor framing the writing area, the long readings on plain paper and the source labels close to their text.
4. **Consider a private follow-up.** Let someone carry one question into tomorrow. Start with an explicit, device-only save option and a clear way to erase it.

## Verification and limits

At the initial design review the Next.js production build and 12 unit tests passed. See the [current security review](SECURITY_REVIEW.md) for the later tests and read-only Daily behavior. Local PostgreSQL with pgvector handled paired readings, simultaneous creation, cached translations, and rollback after an invalid replacement. Browser checks covered desktop and mobile, flag switching, saved language, non-submission of private drafts during switching, sharing, questions, archive search, map selection and error recovery. Model and embedding calls used fixtures. The offline demo uses four prepared examples and a word-based map. The production map uses stored embeddings and UMAP. No live user data, deployment or provider key was used.
