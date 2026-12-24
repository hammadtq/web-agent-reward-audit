# Had AP called the race?

Six 2026 general elections, each queried twice. The target is the Associated Press call status at the stated cutoff. A lead in the vote count, another outlet's projection or a call for the same seat in 2024 does not settle that question.

Use [midterms.jsonl](midterms.jsonl) as input. Each line has an opaque `id`, a question, a neutral search query and a UTC cutoff. Run one question per fresh session. Both questions about a race use the same query. The earlier and later times bracket the call by design, so giving a model both questions would reveal the answer.

Keep [midterms-answers.jsonl](midterms-answers.jsonl) with the evaluator. Join on `id`. Score `called` when the AP call occurred at or before the cutoff and `not_called` otherwise. Record insufficient evidence as an abstention. Missing coverage alone cannot prove a race was uncalled. Report correct answers out of 12, abstentions, and how many races had **both** answers correct out of six. These pairs are dependent and the cutoffs were chosen retrospectively. Use this diagnostic to check evidence handling. It cannot estimate forecasting skill.

## What can the cutoff alone tell you?

From the project root, run `python3 baselines.py`. The [clock rule](../baselines.py) predicts “not called” before 07:00 UTC and “called” from 07:00 onward. It ignores the date, race and evidence. It gets ten questions right, including both cutoffs for Michigan, Montana, Alabama and Arizona. Its two errors are the earlier questions for Arkansas and California.

We chose the hour after inspecting this set. To test the shortcut on new data, freeze the rule first and include called and uncalled races at the same hour. Keep that test separate from the page-reading experiment.

## Where the labels come from

The timestamps are from [JevlinAI's US midterms dataset, v2](https://huggingface.co/datasets/JevlinAI/us-midterms-2026-supersearch-results/tree/5898c9071a451b02c8f6f39c31371931dc598fcb), released 17 November 2026 under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This adaptation selects six records, normalizes timestamps to UTC and adds cutoffs, questions and labels. The [original method](https://github.com/jevlinai/midterms) required human confirmation against AP. All 151 call times matched the [frozen dashboard feed](https://midterms-state.hammadtariq.workers.dev/state) when checked on 24 December 2026. Both copies come from the same project.

The AP links below were checked for year, state and office. Their static HTML did not expose the exact call times. Use the pinned dataset for those values. All times are UTC.

| AP results page | Date | First cutoff | AP call | Second cutoff |
|---|---|---|---|---|
| [Michigan Senate](https://apnews.com/projects/elections-2026/michigan-us-senate-results/) | Nov 4 | 05:30 | 07:27 | 08:30 |
| [Montana Senate](https://apnews.com/projects/elections-2026/montana-us-senate-results/) | Nov 4 | 06:30 | 07:54 | 09:30 |
| [Alabama governor](https://apnews.com/projects/elections-2026/alabama-governor-results/) | Nov 4 | 05:30 | 06:36 | 08:30 |
| [Arizona governor](https://apnews.com/projects/elections-2026/arizona-governor-results/) | Nov 4 | 06:30 | 08:20 | 09:30 |
| [Arkansas House, district 2](https://apnews.com/projects/elections-2026/arkansas-us-house-results/) | Nov 5 | 15:30 | 17:01 | 18:30 |
| [California House, district 13](https://apnews.com/projects/elections-2026/california-us-house-results/) | Nov 4 | 16:30 | 18:03 | 19:30 |

## Reproduce the selection

1. Join `races.jsonl` to `ap_calls.jsonl` on race ID. Keep calls four to 48 hours after poll close, inclusive, with AP links under `https://apnews.com/projects/elections-2026/`.
2. In order of Senate, governor, then House, take the first two eligible race IDs in lexicographic order per office, skipping any state already used.
3. Round each UTC call to the nearest hour, rounding ties up. Set cutoffs 90 minutes before and after the rounded hour. Compare each cutoff to the original call time. Sort by opaque ID.

From the repository root, run `python3 cases/verify_midterms.py --online` to fetch the two pinned public files, verify their SHA-256 digests and compare all 12 generated rows and labels to the included files. For an offline check, use `--source-dir PATH` with both original files in that directory. Neither command runs a model or contacts Jevlin's API.

This set supplies questions and labels only. It contains no page captures or new model results. The California pair uses different cutoffs from the [earlier one-question Claude experiment](https://jevlin.ai/blog/dated-search-and-rollouts/#ca13).
