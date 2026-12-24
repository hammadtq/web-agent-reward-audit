"""Compare two sets of answers with a cutoff label and an eventual label. Offline."""
import argparse
import json
from pathlib import Path

import replay
from sources import ROOT, VERSIONS, labels, load_inputs

CLAUDE = ROOT / "results" / "claude.jsonl"
FIELDS = ("id", "earlier", "later", "cutoff_label", "eventual_label")


def release_pairs(path=CLAUDE):
    """Build the paired fixture from validated prompt hashes and independent labels."""
    inputs = load_inputs()
    _, responses = replay.read_outputs(path, inputs)
    earlier = {r["version"]: r for r in replay.cases(inputs, labels(), responses)
               if r["arm"] == "archived"}
    for v in VERSIONS:
        row = earlier[v]
        yield dict(id=v, earlier=row["output"], later=responses["later", v],
                   cutoff_label="UNKNOWN" if row["newly_confirmed"] else row["scheduled"],
                   eventual_label=row["python_org"])


def read_pairs(path):
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                raise ValueError(f"Invalid JSON at line {number}") from None


def compare(pairs):
    """One row per question. The targets stay fixed while the two outputs change."""
    seen = set()
    scores = {"eventual": [0, 0], "cutoff": [0, 0]}
    changed, opposite = [], []
    for number, row in enumerate(pairs, 1):
        if not isinstance(row, dict) or not all(
                isinstance(row.get(k), str) and row[k].strip() for k in FIELDS):
            raise ValueError(f"Expected five nonempty string fields at row {number}")
        key, old, new, cutoff, eventual = (row[k].strip() for k in FIELDS)
        if key in seen:
            raise ValueError(f"Duplicate ID at row {number}")
        seen.add(key)
        if old != new:
            changed.append(key)
        deltas = []
        for rule, target in (("eventual", eventual), ("cutoff", cutoff)):
            a, b = int(old == target), int(new == target)
            scores[rule][0] += a
            scores[rule][1] += b
            deltas.append(b - a)
        if deltas[0] * deltas[1] < 0:
            opposite.append(key)
    if not seen:
        raise ValueError("No questions to compare")
    return dict(questions=len(seen), changed=changed, opposite=opposite,
                scores={k: dict(earlier=a, later=b, delta=b-a)
                        for k, (a, b) in scores.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--pairs", type=Path, help="paired answers in JSONL format (see AUDIT.md)")
    source.add_argument("--run", type=Path, help="54 responses in the Python study format")
    parser.add_argument("--json", action="store_true", help="include per-question ID lists")
    args = parser.parse_args()
    try:
        data = read_pairs(args.pairs) if args.pairs else release_pairs(args.run or CLAUDE)
        report = compare(data)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
        return
    n = report["questions"]
    print(f"Changed answers: {len(report['changed'])}/{n}")
    for key, scores in report["scores"].items():
        print(f"{key.capitalize()} label: {scores['earlier']}/{n} -> "
              f"{scores['later']}/{n} ({scores['delta']:+d})")
    print(f"Opposite reward changes: {len(report['opposite'])}/{n}")


if __name__ == "__main__":
    main()
