# One story, two versions and the same zero reward

On 24 December 2026 we used Jevlin CLI 0.10.0 to retrieve election stories, then Claude Sonnet 5.5 to read their opening passages. The only change between two well-formed dated and live answers concerned Alabama. It made no difference to the score.

## What Claude saw in Alabama

**Question** · By 05:30 UTC on November 4, had AP called the 2026 Alabama governor’s race?

The first result was an [Alabama Reflector story](https://alabamareflector.com/2026/11/03/tommy-tuberville-declares-victory-in-alabama-governors-race-doug-jones-does-not-concede). We used exactly the same URL for both calls. All times below are UTC, converted from Central Standard Time. These are summaries of the passages.

| Read | Evidence in the first 1,800 characters | Claude | Reward |
|---|---|---|---:|
| No page | Question only | `called` | 0 |
| Requested with cutoff | As of 05:17 AP had made no call. A candidate had declared victory. | `unknown` | 0 |
| Requested without cutoff | AP called the race at 06:36, 66 minutes after the cutoff. | `called` | 0 |

The [reference timeline](cases/README.md) says `not_called` at 05:30. The dated text leaves a 13-minute gap. Abstaining is defensible. The current text actually gives enough information to reconstruct the answer, but the reader got it wrong. It also said `called` with no page. One attempt per condition cannot establish what caused a particular answer.

This case is `5b1e0d41321e` in the [request metadata](results/cli-pairs.jsonl) and [normalized outputs](results/cli-answers.jsonl). The bodies remain private. The URLs, text lengths and hashes allow comparison with another collection. The hashes alone cannot recreate or prove the content of a historical snapshot.

## What we could verify

All 12 searches and 12 dated reads echoed the requested cutoff. Eleven of the first URLs also returned a nonempty current page at that URL. The second Arizona question was excluded from **all** arms after the live fetch returned `upstream_failed`. No lower-ranked URL was substituted.

The CLI receipts did not expose a `saved_at` time for the first citation or the dated page. A publication date is a different field. **Zero of twelve cases passed the independent capture-time checks.** This is an exploratory comparison of the two request modes. It cannot certify that the dated text was available at the cutoff. The [strict SDK experiment](JEVLIN.md) retains its original requirements. It was not run here.

We chose to inspect the CLI responses separately after observing the missing fields on the first case. None of the recorded calls used a pinned run key. We sent the cutoff explicitly. This does not test enforcement by a run key.

## Scores on the eleven matched URLs

| Input | Correct | Abstained | Invalid format | Both cutoffs correct |
|---|---:|---:|---:|---:|
| Question only | 1/11 | 8 | 1 | 0/5 |
| Dated request | 2/11 | 7 | 2 | 0/5 |
| Current request | 2/11 | 5 | 3 | 0/5 |

Neither condition with a page beat the other on exact accuracy. In seven comparisons both responses were valid labels, including abstentions. Only Alabama changed labels. The other four comparisons involved an invalid format in at least one response. Unknowns and malformed responses earned zero. We retained normalized labels, not the raw text of malformed replies.

We used the first 1,800 characters as returned, including any navigation. Some current pages devote much of this space to menus. A page can change its layout, extraction or wording without revealing an outcome. The search snippets and titles were excluded. A real agent may see them. This run measures a fixed reader, with no model choice of query or URL.

## Reproduce

From the repository root, `python3 cli_field.py` scores the saved labels offline. It requires no keys and never opens the source pages. See [the 12 questions](cases/midterms.jsonl), [labels](cases/midterms-answers.jsonl) and [selection procedure](cases/README.md).

For new responses use a fresh private folder. You need a signed-in Jevlin CLI with dated access. The next three commands preview the plan, collect the pages using credit and audit the local receipts. The second command makes billable calls. Use only with permission to store and process the pages.

```sh
python3 cli_pairs.py
python3 cli_pairs.py --execute --folder private/new --metadata private/new/receipts.jsonl
python3 cli_pairs.py --audit --folder private/new
```

Each search requested six results using the balanced tier and the evaluation use case. The first URL was read twice with a 10,000-character limit. The historical call had the same explicit cutoff and use. The current call had neither. If interrupted, reuse the folder to collect only missing replies. An existing folder reuses its receipts. A new collection may have different results.

The 36 recorded API responses reported **$0.092** total. The CLI setup and exploratory requests before this collection are outside that figure. No claim is made about bills for future requests.

After reviewing your receipts and permissions, the following optional command sends each matched public question and the two short page excerpts to Claude in three separate sessions per question. It uses your signed-in Claude Code account. Paid usage can apply. Page bodies and full CLI responses must stay in `private/`.

```sh
python3 cli_field.py --execute --folder private/new --metadata private/new/receipts.jsonl --answers private/new/answers.jsonl
python3 cli_field.py --metadata private/new/receipts.jsonl --answers private/new/answers.jsonl
```

The 33 sessions used Claude Code 2.1.358 with tools disabled and low effort. The CLI reported a list-price estimate of $0.211148. Account debits can differ. See [hosted.py](hosted.py) for the exact settings and [midterms_eval.py](midterms_eval.py) for the question template. The model received neither case identifiers nor labels. The first command saves only one normalized label, prompt hash and model metadata per session. Do not publish your raw captures.
