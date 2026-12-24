"""Offline shortcuts for the election questions and the Python reader test."""
from collections import Counter, defaultdict
import json

from jevlin_collect import cutoff
from replay import cases, read_outputs
from sources import ROOT, labels, load_inputs


def by_id(path):
    items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    indexed = {item["id"]: item for item in items}
    if not items or len(indexed) != len(items):
        raise ValueError(f"Empty or duplicate records in {path}")
    return indexed


def clock_guess(stamp):
    # Chosen after seeing these cutoffs. Only the UTC hour goes into the prediction.
    return "called" if cutoff(stamp).hour >= 7 else "not_called"


def score_elections(predictions, answers):
    races = defaultdict(list)
    for key, guess in predictions.items():
        row = answers[key]
        races[row["race_id"]].append(guess == row["answer"])
    pairs = [hits for hits in races.values() if len(hits) == 2]
    return (sum(sum(hits) for hits in races.values()), len(predictions),
            sum(all(hits) for hits in pairs), len(pairs))


def election_results():
    questions = by_id(ROOT / "cases/midterms.jsonl")
    predictions = {
        "always not_called": dict.fromkeys(questions, "not_called"),
        "clock only": {key: clock_guess(q["cutoff"]) for key, q in questions.items()},
    }
    answers = by_id(ROOT / "cases/midterms-answers.jsonl")
    reads = by_id(ROOT / "results/cli-pairs.jsonl")
    if questions.keys() != answers.keys() or questions.keys() != reads.keys():
        raise ValueError("Election records do not align")
    for name, guesses in predictions.items():
        yield "all", name, score_elections(guesses, answers)
        matched = {key: guess for key, guess in guesses.items() if reads[key]["matched"]}
        yield "matched", name, score_elections(matched, answers)


def reader_results():
    inputs = load_inputs()
    reference = labels()
    qwen = read_outputs(ROOT / "results/completions.jsonl", inputs)[1]
    claude = read_outputs(ROOT / "results/claude.jsonl", inputs)[1]
    for name, predictions in [
        ("Qwen", qwen), ("Claude", claude),
        ("always UNKNOWN", dict.fromkeys(qwen, "UNKNOWN")),
        ("always 2026-02-03", dict.fromkeys(qwen, "2026-02-03")),
    ]:
        earlier = [r for r in cases(inputs, reference, predictions) if r["arm"] == "archived"]
        known = [r for r in earlier if not r["newly_confirmed"]]
        pending = [r for r in earlier if r["newly_confirmed"]]
        if not known or not pending:
            raise ValueError("Both types of question are required")
        hits = sum(r["as_of"] for r in known)
        holds = sum(r["abstain"] for r in pending)
        best_fixed_date = max(Counter(r["scheduled"] for r in known).values())
        passes = hits > best_fixed_date and hits + holds > len(pending)
        yield name, (hits, len(known), holds, len(pending), passes)


def main():
    print("Election questions. The 07:00 UTC threshold was chosen after inspecting this set.")
    print("Matched includes only questions with both page reads. Neither rule reads a page.")
    for subset, name, (hits, total, both, pairs) in election_results():
        print(f"{subset:8} {name:18} questions {hits}/{total}, both correct {both}/{pairs}")
    print("\nPython releases at the cutoff. Beat the best constant date on confirmed releases")
    print("and beat constant UNKNOWN overall.")
    for name, (hits, known, holds, pending, passes) in reader_results():
        print(f"{name:18} confirmed {hits}/{known}, pending {holds}/{pending}, "
              f"total {hits + holds}/{known + pending}, {'PASS' if passes else 'FAIL'}")


if __name__ == "__main__":
    main()
