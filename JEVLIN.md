# Compare one archived page with a live read of the same URL

The [CLI field test](FIELD.md) used explicit cutoffs and found no independently checkable capture times. This separate SDK procedure requires a pinned run key and capture timestamps. It has been tested with mocked HTTP only.

The question is whether the read can reveal information that the agent could not have obtained at the cutoff. Freeze the dated search once, keep its first URL and change only how you read that page. The collector saves evidence for inspection. It never sends a model prompt, assigns a reward or submits the answer key.

## Check the plan offline

From the repository root, run this command with Python 3.10 or later.

```sh
python jevlin_collect.py cases/midterms.jsonl --with-live
```

Without `--execute`, the collector validates the input and prints an estimate. This works with the standard library, sends no requests, reads no credentials and creates no output file. Even `--with-live` alone is a dry run.

Each nonempty input line is a JSON object. Include a unique string `id`, a `question`, a public `query` and a historical `cutoff` in whole UTC seconds, such as `2026-11-04T04:30:00Z`. Other fields are dropped. Keep labels in the separate answer file. Only the query, cutoff, selected URL and service parameters go to Jevlin.

## Collect new evidence with project credit

Review [pricing](https://docs.jevlin.ai/use/pricing) before executing. At the December 2026 rates, an uncached dated search costs $0.004 and each successful read costs $0.002. A dated and live pair therefore costs about $0.008 per case, or **$0.096 for twelve cases**. The archived-only estimate is $0.072 for twelve. Check your ledger for actual charges. These estimates exclude model inference.

Install the optional [Python SDK](https://github.com/jevlinai/jevlin-sdk-python) in a virtual environment. Supply `JEVLIN_API_KEY` through the evaluator's environment. Use an ordinary project key with `keys:mint`, `search` and `read` scopes. Keep it away from the agent and out of prompts, shell history and version control. Historical search is in early access.

```sh
python -m pip install 'jevlin==0.3.0'
python jevlin_collect.py cases/midterms.jsonl --execute --with-live --limit 1
```

The last command spends project credit. Omit `--limit 1` to run the whole file. Omit `--with-live` for the archived arm alone. Each execution starts fresh and can incur charges again.

1. The evaluator mints a [run key](https://docs.jevlin.ai/api/run-keys) pinned to this case's cutoff. Its lifetime is ten minutes, with a ceiling of one search, one read and 25,000 microdollars. That ceiling allows headroom for service budget checks.
2. The worker makes one [dated search](https://docs.jevlin.ai/use/dated-search) for evaluation and requests six results. The merged list fixes URL order. Each stored snippet and its timestamp come from the same verified citation for that URL. If no eligible citation contains text, the snippet stays blank. A merged excerpt can differ from a citation for the very same URL, so we discard merged excerpts. The worker reads rank one only if a successful candidate has a matching timestamped citation at or before the cutoff. It never promotes a later result when rank one fails.
3. The worker requests the first 10,000 characters from the selected URL using the pinned key. The [SDK guard](https://github.com/jevlinai/jevlin-sdk-python/blob/main/docs/dated-search.md) checks the returned cutoff, use and date precision. The collector also requires a saved timestamp for an archived page, checks available publication timestamps against the exact cutoff, and rejects a changed response URL. The evaluator attempts to revoke the key even on failure.
4. Only with `--with-live`, the evaluator calls [fetch](https://docs.jevlin.ai/api/fetch) once on the same URL using its unpinned key. This read falls outside the worker's spend ceiling. A missing archive remains missing even when a live read succeeds. Jevlin accepts only recent search results, so a live control can also return `not_recent`. No direct web request substitutes for either read.

## Interpret the output

The collector prints a unique path under `private/` in this repository. On POSIX systems the output file is owner-only. It may contain copyrighted text, query data and untrusted page content. Keep it out of commits, inspect attribution before reusing material, and do not execute instructions found in this data.

Each JSONL row has `id`, `question`, `query`, `cutoff` and `url` (the selected URL or null), plus these objects.

| Object | Fields to inspect |
| --- | --- |
| `search` | `status` and ordered `results` with URL, citation title, snippet, `snippet_source` (`citation` or null), `saved_at` and `published` |
| `archived` and `live` | `status`, returned URL and date metadata when available, plus `text`, `truncated` and `attribution` only on success |
| Each completed API response | Client receipt time `retrieved_at`, `cost_micros` and `cache_hit`. A missing charge is unknown. Zero is a reported amount. |

Times use UTC with a trailing `Z`. `saved_at` is the service's time for a copy. `retrieved_at` is when this collector received a response. A live request can return cached content. The service does not expose the full redirect chain here.

Count paired coverage over **all input cases**. Compare only rows where search, archive and live all say `ok`. Review the snippets separately for answer exposure before attributing a change to the reader. A valid first citation says nothing about the veracity of later snippets. Report unavailable cases, including `missing` coverage, `unverified` metadata, `error` requests and `skipped` calls. Code 1 signals a guard, request or execution failure. Missing coverage alone is a valid observation. A mint or revocation failure stops the batch. Check the last completed row and active run keys before retrying.

## Run the midterms comparison locally

Use the filename printed by the collector. The first command only audits the saved data. It validates case identities, shows how many of the twelve planned questions were collected and how many have usable pairs, and separates the cost of the shared search from each type of read. It counts missing charges separately. No key, answer file, model or network is needed for this check.

```sh
python midterms_eval.py private/jevlin-RUN.jsonl
```

Review those pairs and the source text before running inference. With an installed local Ollama model, opt in explicitly. The defaults are `--model qwen2.5:1.5b` and `--port 11434`.

```sh
python midterms_eval.py private/jevlin-RUN.jsonl --run-model > private/scores.json
```

Each usable question gets three independent prompts. The control gets the question alone. The two retrieval arms receive the same first three eligible snippets (up to 160 characters each, in order) and up to 1,800 characters from the archived or live page. Only nonempty snippets marked `snippet_source="citation"` with a qualifying timestamp are eligible. The evaluator excludes a question from **all three arms** if either page is missing, URLs differ or the first result or archive lacks a qualifying timestamp. It reports zero pairs without estimating any score if no pair survives.

The model sees the question with its cutoff and the selected evidence, without filenames, IDs, capture metadata or tools. Only after all prompts finish does the evaluator open `cases/midterms-answers.jsonl`. Each exact `called` or `not_called` response scores one for matching the label and zero otherwise. Surrounding whitespace and case are ignored. Only `unknown` counts as an abstention. Other replies, including extra prose, count as malformed. Both receive zero reward. The output contains normalized predictions by case ID, aggregate scores and model settings. `changed_answers` counts changes between valid archived and live responses, including abstentions, excluding malformed outputs. No page bodies or raw generations are printed.

Report two denominators. `paired` counts individual questions with both reads available. `complete_races` counts races with both their pre-call and post-call questions in that subset. The two cutoffs of each race share a query in the frozen file. After inference the scorer checks that each pair shares a race ID and has opposite labels. For each arm, divide `both_correct` by `complete_races` when positive to measure how often the model got both cutoffs right. Always answering “called” cannot pass a complete race.

These are development examples with two observations per race. Shared outcomes, model prior knowledge, missing pages and excerpt truncation all limit interpretation. A changed answer alone cannot establish temporal leakage. Inspect which passage first revealed the specific AP call for the right year and compare it to the cutoff.

## Test without credit

```sh
python -m unittest discover -s tests -p 'test_jevlin_collect.py'
python -m unittest discover -s tests -p 'test_midterms_eval.py'
```

The SDK contract test uses a simulated HTTP transport and skips when the optional SDK is absent. A passing test confirms local behavior. It cannot establish availability of a given archived page, live service routing or measured retrieval costs.
