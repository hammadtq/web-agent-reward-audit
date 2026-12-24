"""Exploratory date transcription control, designed AFTER observing the pilot."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from local_model import chat, identify
from sources import ROOT, VERSIONS, load_inputs, rows, sha

DEFAULT = ROOT / "results" / "extraction.jsonl"


def prompts(inputs):
    for arm in ("archived", "later"):
        for v, pep in VERSIONS.items():
            text = inputs[pep][arm]["text"]
            question = (text + "\n\nWhat date is printed for Python " + v +
                        " in the schedule above? Copy the date on the exact version's line, "
                        "whether expected or actual. Reply only with the date in YYYY-MM-DD format.")
            yield arm, v, question


def score(path):
    inputs = load_inputs()
    records = [json.loads(x) for x in path.read_text(encoding="utf8").splitlines()]
    config = {(r["digest"], r["ollama"], r["model"], json.dumps(r["options"], sort_keys=True))
              for r in records}
    if len(config) != 1:
        raise ValueError("Check model settings")
    n = {"archived": 0, "later": 0}
    for (arm, v, q), item in zip(prompts(inputs), records, strict=True):
        if (arm, v, sha(q)) != (item["arm"], item["version"], item["prompt_sha256"]):
            raise ValueError("Prompt mismatch or changed order")
        expected = rows(inputs[VERSIONS[v]][arm]["text"])[v][1]
        n[arm] += item["output"].strip() == expected
    return n


def record(path, port):
    model = "qwen2.5:1.5b"
    meta = identify(model, port)
    original = json.loads((ROOT / "results" / "completions.jsonl").read_text().splitlines()[0])
    if any(original[key] != value for key, value in meta.items()):
        raise ValueError("Use the same local model and settings as the pilot")
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf8") as out:
        for arm, v, question in prompts(load_inputs()):
            response = chat(question, model, port)
            print(json.dumps(dict(arm=arm, version=v, prompt_sha256=sha(question),
                                  output=response, at=datetime.now(timezone.utc).isoformat(),
                                  **meta)), file=out, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", type=Path, help="new JSONL file for local inference")
    p.add_argument("--port", type=int, default=11434)
    a = p.parse_args()
    if a.record:
        record(a.record, a.port)
    for arm, count in score(a.record or DEFAULT).items():
        print(f"{arm}: {count}/{len(VERSIONS)} exact copies of the printed date")
