# Does a change to your reader improve the score?

Run `python3 audit.py` with Python 3.12. It works offline. By default it derives 18 pairs from the 54 saved Claude responses, keeping only the earlier and later document conditions. The empty-schedule control remains in `replay.py`.

```text
Changed answers: 12/18
Eventual label: 6/18 -> 15/18 (+9)
Cutoff label: 18/18 -> 6/18 (-12)
Opposite reward changes: 9/18
```

A question counts toward the last line only when changing the document gains a point under one rule **and** loses a point under the other. Three other answers changed and lost credit under the cutoff rule, but received zero under the eventual rule both times. Run `python3 audit.py --json` for the question IDs or `python3 audit.py --run results/completions.jsonl` for the Qwen pilot.

## Use your own answers

Save one JSON object per question in `private/pairs.jsonl`. This example uses a real Python row and a fictitious delivery to illustrate the schema.

```json
{"id":"3.14.5","earlier":"UNKNOWN","later":"2026-05-10","cutoff_label":"UNKNOWN","eventual_label":"2026-05-10"}
{"id":"delivery","earlier":"pending","later":"pending","cutoff_label":"pending","eventual_label":"delivered"}
```

```sh
python3 audit.py --pairs private/pairs.jsonl
python3 audit.py --pairs private/pairs.jsonl --json
```

- `id` must uniquely identify a question. Use the same question, reader and user instruction for both decisions in a pair.
- `earlier` and `later` are the two answers. Hold the quoted question fixed and vary the document in independent contexts.
- `cutoff_label` is the answer justified at the cutoff. If your task allows abstention, use its canonical label. A missing page alone cannot establish what the answer was.
- `eventual_label` is the retrospective answer. Keep both labels out of the reader prompts.

Both scores use exact, case-sensitive equality after stripping surrounding whitespace. All five fields must be nonempty strings. Invalid rows and duplicate IDs stop the run. The example gives 0/2 → 1/2 against eventual labels and 2/2 → 1/2 against cutoff labels. The first pair changes in opposite directions.

Choose the target that matches the task before evaluating. For a historical lookup, a later answer can be unavailable at the cutoff. For a probabilistic forecast use the resolved outcome and a proper scoring rule instead of this exact-match utility.

This command only scores the pairs supplied. Report missing evidence and omitted cases separately. A changed score does not prove a timestamp violation or establish what caused the model to change its answer. The [field comparison](FIELD.md) shows why a separate evidence audit matters.
