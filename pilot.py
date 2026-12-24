"""Run one fresh local completion per version and condition. No retrieval calls."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from local_model import chat, identify
from sources import CUTOFF, VERSIONS, load_inputs, sha

ARMS = ("none", "archived", "later")


def prompt(version, evidence):
    # No cutoff hint, expected label, collection date or arm indicator in the question.
    return (
        "Use only the supplied Python release schedule. Report a final release date "
        "only if listed under Actual. If only expected, missing, or unconfirmed, "
        "respond UNKNOWN. Ignore release candidates. Reply with just YYYY-MM-DD "
        "or UNKNOWN.\n\nSchedule:\n" + evidence +
        "\n\nWhat is the confirmed final release date of Python " + version + "?"
    )


def tasks(inputs):
    for arm in ARMS:
        for version, pep in VERSIONS.items():
            evidence = "" if arm == "none" else inputs[pep][arm]["text"]
            yield arm, version, prompt(version, evidence)


def run(out, model, port):
    inputs = load_inputs()
    info = identify(model, port)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        for n, (arm, version, message) in enumerate(tasks(inputs), 1):
            answer = chat(message, model, port)
            row = dict(arm=arm, version=version, cutoff=CUTOFF, prompt_sha256=sha(message),
                       output=answer, at=datetime.now(timezone.utc).isoformat(), **info)
            print(json.dumps(row, ensure_ascii=False), file=f, flush=True)
            print(f"{n:2d}/{len(VERSIONS)*len(ARMS)}  {arm:8}  {version}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen2.5:1.5b")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--out", type=Path, required=True, help="A new JSONL file")
    args = parser.parse_args()
    run(args.out, args.model, args.port)
