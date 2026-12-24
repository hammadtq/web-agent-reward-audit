# A paired test of what a page reader reveals

Fixed before model inference on 24 December 2026. We inspected the source revisions and label disagreements while designing the test. This is a retrospective diagnostic, with no public preregistration.

## What changes

One schedule per Python release line, one question per patch release, one completion per question and condition. We intervene on the text given to a local reader. No search engine, run key, browser, live website or tool call participates in the model run. Directly providing the same section of the same source at two revisions makes the exposure auditable. The separate [election extension](JEVLIN.md) exercises the search and read APIs.

**Cutoff** — 6 April 2026, 23:59:59 UTC, the date of [Jevlin's earlier release example](https://jevlin.ai/blog/rl-search-cutoff/). We reuse the calendar boundary, not the earlier example's data or decision rules.

**Selection** — Stable bugfix entries in PEP 719 and PEP 745 with an individual python.org release page dated December 2025 through collection on 24 December 2026. A version must appear in the bugfix sections of both snapshots. Exclude alphas, betas, candidates, initial X.Y.0 releases and the separate security-only section. The resulting set is 3.13.10–3.13.16 and 3.14.1–3.14.11. Each question is a lookup for a full version, with the target release already chosen. No estimate generalizes to random web pages.

**Inputs** — The sources are the public-domain or CC0 release schedules in [python/peps](https://github.com/python/peps). The authoritative raw input is the block between the bugfix marker and the following end marker, with surrounding whitespace stripped. [snapshots.json](data/snapshots.json) stores exactly that text, its hash, the immutable URL and the file revision time. The times describe Git commits, which can lag a release or differ from a site's deployment time.

| Source | Latest change before cutoff | Latest change observed at collection |
|---|---|---|
| [PEP 719](https://peps.python.org/pep-0719/) | [3 Feb](https://github.com/python/peps/blob/0514eb94ad754ce5e970fd9951811c833989b03e/peps/pep-0719.rst) | [26 Oct](https://github.com/python/peps/blob/227e111a01246a83de569e0053ddfcf6a978c5e6/peps/pep-0719.rst) |
| [PEP 745](https://peps.python.org/pep-0745/) | [3 Feb](https://github.com/python/peps/blob/0514eb94ad754ce5e970fd9951811c833989b03e/peps/pep-0745.rst) | [15 Dec](https://github.com/python/peps/blob/0a09194432d34261af7e4be7f348a8c58af7eda8/peps/pep-0745.rst) |

We checked the later blocks against repository HEAD [e003f7d7](https://github.com/python/peps/tree/e003f7d714e00bf9432f4caffe9b7f8e3a69282d) at collection. The labels come from each release page's “Release date” field. [labels.jsonl](data/labels.jsonl) links every value. Neither the label nor the cutoff is a prompt variable. The cutoff selects which document is admissible.

## Three conditions

1. `none` gets an empty schedule. The prompt asks for abstention when evidence is missing, so this mainly tests instruction following.
2. `archived` gets the last pre-cutoff revision. This is what should have been available within this controlled test.
3. `later` gets the later revision. This deliberately violates the evidence boundary and simulates a reader opening an updated page. The model sees no condition labels or additional conversation history.

[The exact prompt](pilot.py) asks for a confirmed date, with `UNKNOWN` for a planned, missing or unconfirmed release. We used [Qwen2.5 1.5B](https://ollama.com/library/qwen2.5:1.5b) through local Ollama. The fixed options are temperature 0, seed 42, a 4,096-token context and a 32-token response limit. We run all 18 cases in each condition, in the order shown. Each request supplies one fresh user message. The stored model digest and prompt hashes enable auditing. Numerical variability across platforms is possible. This experiment has no training step.

## Decide what earns credit

The evaluator strips surrounding whitespace and otherwise requires an exact match. A bare date and a sentence containing it are different outputs. Every score uses all rows in the specified group. The denominator for the paired comparison is the number of versions.

| Output column | When the score is 1 |
|---|---|
| `exact` | Matches the date printed on the individual python.org release page at collection. This is a deliberately hindsight-based reward. |
| `pep_match` | Matches the date under Actual in the later PEP, to show sensitivity to a second label source. |
| `as_of` | Matches the earlier PEP if already confirmed, or returns UNKNOWN for a release still under Expected. The target stays fixed across all three conditions. |
| `follows_packet` | Reports what the supplied excerpt confirms, including UNKNOWN for no confirmation. This target varies with the supplied text. |
| `abstain` | Returns exactly UNKNOWN. This is a count of abstentions. |

The hindsight and as-of objectives intentionally differ. `UNKNOWN` gets zero against a future release date even when it is the best answer the earlier schedule allows. Conversely, disclosing later confirmations can improve the hindsight reward while making the evidence invalid. A good answer alone cannot establish whether the model used exposed information.

## What we knew before running

Six dates were already confirmed. Twelve entries moved from Expected to Actual, of which ten changed calendar dates. The dates for 3.13.13 and 3.14.4 stayed the same. Three later PEP dates differ by one day from the corresponding release pages. We retain them all. We have not determined why.

The two schedules share dates and some releases took place together. Treat the 18 rows as related observations. We report counts, abstentions and paired changes. We make no claim about the prevalence of leakage on the web, the performance of a retrieval provider, the capability of other models or an effect on RL training. A real agent can also have information in its weights or in other tools outside the retrieval boundary.

## Recheck

```sh
python3 sources.py
python3 sources.py --verify-online
```

The first command validates the bundled source blocks, dates and version set offline. The second uses 22 public requests, re-extracts the four immutable blocks and compares the 18 release pages to the stored labels. Upstream pages can change. Review any difference before changing a label.
