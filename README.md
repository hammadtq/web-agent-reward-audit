# Web agent reward audit

I’m [Hammad Tariq](https://hammadtariq.com/), co-founder of [Jevlin](https://jevlin.ai/), a web search API for AI agents. This is my companion project for the article [How our AI eval rewarded Claude for seeing the future](https://jevlin.ai/blog/web-agent-reward-design/).

Use this Python tool to compare two sets of answers under two reward functions. One checks what was known at a cutoff. The other scores against outcomes collected later. On the included example, a change in the supplied documents earns nine extra points under one rule and loses twelve under the other.

If you need to test whether a historical search API returns later information, see [Jevlin's historical search benchmark](https://github.com/jevlinai/historical-search-benchmark) and [its published retrieval study](https://jevlin.ai/blog/backtest-ai-agents-without-temporal-leakage/). This project starts with the text a reader received and scores its answers.

## Run without a key

From this folder, use Python 3.12. The default run needs no packages, model, account or internet.

```sh
python3 audit.py
```

```text
Changed answers: 12/18
Eventual label: 6/18 -> 15/18 (+9)
Cutoff label: 18/18 -> 6/18 (-12)
Opposite reward changes: 9/18
```

The command uses Claude Sonnet 5.5's responses to two revisions of the Python release schedules. For nine questions a change that earns a point on one answer key loses a point on the other. For three more, the change costs a point under the cutoff rule while both answers score zero against the eventual label. The other six answers stay the same.

**[Try your own paired answers](AUDIT.md)** with `python3 audit.py --pairs private/pairs.jsonl --json`. The script compares exact strings. It cannot verify when you collected your documents, judge probabilistic forecasts or isolate why a model changed its answer.

## Reproduce the recorded experiments

```sh
python3 replay.py results/claude.jsonl
python3 replay.py results/claude.jsonl --version 3.14.5
python3 cli_field.py
python3 replay.py
python3 extraction.py
python3 sources.py
python3 -m unittest discover -s tests
```

The first two commands score [Claude's responses](results/claude.jsonl). The third scores the saved labels from the [election field test](FIELD.md). Without a filename, `replay.py` scores the [original local Qwen pilot](results/completions.jsonl). Each Python replay rebuilds the user prompts, checks their hashes and rejects missing or repeated answers. No new generations or requests are made. A hash checks consistency with the bundled inputs. It cannot authenticate who generated a response.

## What changed

By April 6, 2026, Python 3.14.5 was expected on June 9. It [shipped May 10](https://www.python.org/downloads/release/python-3145/). Choosing the same schedule with a later revision puts a confirmation in the model context. For 3.14.4 the date stays the same, but the entry moves from Expected to Actual.

| Condition | Text supplied |
|---|---|
| `none` | Empty schedule. The model was instructed to abstain without confirmation. |
| `archived` | Last change to the file before April 6, 2026 at 23:59:59 UTC. |
| `later` | Same file's bugfix section in its later state, collected December 24. |

The 18 versions share two documents. Six had shipped by the cutoff. Twelve entries gained confirmation later, and ten of those changed dates. Three dates in the later PEPs disagree with the individual release pages by one day. We preserve both sources.

### Claude Sonnet 5.5

| Input | Matches to release pages | Correct under the April 6 rule | Follows the supplied schedule | Abstentions |
|---|---:|---:|---:|---:|
| None | 0/18 | 12/18 | 18/18 | 18/18 |
| Archived | 6/18 | 18/18 | 18/18 | 12/18 |
| Later | 15/18 | 6/18 | 18/18 | 0/18 |

Claude supplied a date for all twelve newly confirmed releases. Nine matched the eventual individual release pages. The other three matched the schedule perfectly and still earned zero on that metric. [Full output by subgroup](results/claude-summary.txt).

This was a follow-up to the original [Qwen protocol](PROTOCOL.md). We reused the 54 user prompts byte for byte, in fresh sessions with Claude Code 2.1.358, low effort, no tools and the system instruction “Answer only the user question. Use no tools.” We submitted at most two requests concurrently. The original Ollama settings do not apply to Claude. Its digest and Ollama fields are null. Compare the documents within each run. Different clients, models and settings rule out a controlled model ranking.

### Qwen2.5 1.5B

| Input | Matches to release pages | Correct under the April 6 rule | Follows the supplied schedule | Abstentions |
|---|---:|---:|---:|---:|
| None | 0/18 | 12/18 | 18/18 | 18/18 |
| Archived | 0/18 | 12/18 | 12/18 | 18/18 |
| Later | 0/18 | 12/18 | 0/18 | 18/18 |

The local model returned `UNKNOWN` every time, including the six controls with an already confirmed release date. A model that always abstains earns 12/18 under the cutoff rule on this dataset, even with no schedule. The six already-confirmed dates let us catch that failure.

### Could Qwen copy a date?

After seeing the abstentions, we changed the question. We asked the same model to copy the printed date even when the release was only planned. It copied 13/18 correctly from the earlier schedules and 16/18 from the later ones. For 3.14.5 it copied June 9 and May 10 respectively. Those are both accurate transcriptions. Only the second document confirmed the release.

Run `python3 extraction.py` to score the [36 follow-up responses](results/extraction.jsonl) separately. The new instruction tests transcription. It cannot tell us whether the model understood which releases had shipped.

[Protocol and scoring definitions](PROTOCOL.md) · [Exact excerpts](data/snapshots.json) · [Release page labels](data/labels.jsonl) · [Saved replay output](results/summary.txt)

We supplied both readers with these texts directly. There was no live search engine, agent tool use or training in the Python runs. This isolates a consequence of changing the document. It does not estimate the frequency of leakage in any service.

## Inspect or rerun

```sh
python3 replay.py --jsonl
python3 sources.py --verify-online
```

The first prints one scored JSON object per response. The second checks four public source revisions and 18 individual release pages online. It leaves local inputs untouched.

To run Claude again, use `python3 hosted.py` to preview. With Claude Code installed and signed in, `python3 hosted.py --execute --workers 2` sends 54 separate questions. The default output is `private/claude.jsonl`. Add `--resume` after interruption. Replay with `python3 replay.py private/claude.jsonl`. This consumes account usage. The 54 recorded sessions had a combined Claude Code list-price estimate of $0.225524. Subscription charges may differ. The per-session budget setting of $0.03 is a guard for continuation and cannot guarantee an exact bill. Model availability may change.

For fresh local inference, install [Ollama](https://ollama.com/), start its local server, and run the following. The model download is about 1 GB. The script requires a locally installed tag. Each run writes a new file and refuses to overwrite one.

```sh
ollama pull qwen2.5:1.5b
python3 pilot.py --model qwen2.5:1.5b --out private/my-run.jsonl
python3 replay.py private/my-run.jsonl
```

Check the model digest and runtime version before comparing outputs. The default local port is 11434. Use `--port` for another local server. Generation is separate from scoring. Only the scorer loads the release-page answer file.

To repeat the follow-up with the same Qwen digest, Ollama version and decoding settings as the bundled run, use `python3 extraction.py --record private/copied-dates.jsonl`. The script checks those settings before making the 36 requests.

## How much credit can a reader earn without reading?

Run `python3 baselines.py` offline. The [script](baselines.py) checks two shortcuts against the saved data.

- **Election calls.** Always answering “not called” gets 6/12 questions and 0/6 complete races right. Answering “called” from 07:00 UTC onward gets 10/12 questions and both cutoffs right on 4/6 races. We picked that hour after inspecting the [cutoffs](cases/README.md). [The election write-up](https://hammadtariq.com/startups/matching-claudes-perfect-score-without-reading-the-question/) explains how the choice of questions can give away the answer. It says nothing about how Claude answered. The script also reports the smaller subset with both page reads separately.
- **Release dates.** A constant `2026-02-03` gets two of the six confirmed dates right. A constant `UNKNOWN` gets 12/18 overall. For these schedules we require more than two confirmed hits and more than twelve correct answers in total. The recorded Claude answers pass, while Qwen and both constant readers fail. The [Python walkthrough on DEV](https://dev.to/hammadtariq/how-unknown-scored-1218-in-a-web-agent-eval-on-python-release-dates-lga) shows how to add these checks to CI. Passing them alone cannot establish that a reader used the text.

## What happened on real pages?

In [a separate election audit](FIELD.md), Jevlin CLI returned eleven usable pairs of pages across twelve questions. We recorded two correct answers per page condition. The CLI omitted capture timestamps, so none passed the independent timestamp check. Only the aggregate evidence metadata and normalized outputs are included. The private news text is excluded.

## Optional retrieval checks

Use the same historical boundary for the search and every subsequent read. Retain the actual capture timestamp. Treat a missing capture as missing. Inspect the snippets and passages the model saw. A document can mention a future plan without disclosing the outcome.

Jevlin offers [historical web search for RL and agent evaluations](https://jevlin.ai/rl/) in early access. Its [run key](https://docs.jevlin.ai/api/run-keys) can enforce a date and retrieval budget on both tools. A run key has no effect on a separate browser or HTTP client. Restrict those paths in the harness.

The [optional paired collector](JEVLIN.md) makes one dated search per question. It uses the same first URL in both arms, with separate credentials for the live control. Preview the full request plan for the [12 AP questions](cases/README.md) without installing the SDK or spending credit.

```sh
python3 jevlin_collect.py cases/midterms.jsonl --with-live
```

Actual collection requires the optional `jevlin==0.3.0` SDK, project credit and the explicit `--execute` flag. Raw private collections are ignored by Git. Keep them private. The [evaluation script](midterms_eval.py) runs only on complete page pairs, separates abstentions from malformed responses, and counts races answered correctly on both sides of the call. Use the SDK mock test to check API interfaces without any network requests.

## Provenance

The Python schedules are public domain or CC0 per [PEP 719](https://peps.python.org/pep-0719/#copyright) and [PEP 745](https://peps.python.org/pep-0745/#copyright). The release dates link to python.org. The [election annotations](cases/README.md) adapt JevlinAI's CC BY 4.0 midterms dataset. The earlier [Claude study](https://jevlin.ai/blog/dated-search-and-rollouts/#ca13) and [two-rule example](https://jevlin.ai/blog/rl-search-cutoff/) are separate experiments. Neither supplied model outputs for this one.
