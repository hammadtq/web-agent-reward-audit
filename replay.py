"""Validate the experiment and score frozen outputs without a key or network."""
import argparse
import json
from pathlib import Path

from pilot import ARMS, tasks
from sources import CUTOFF, ROOT, VERSIONS, iso, labels, load_inputs, rows, sha

DEFAULT = ROOT / "results" / "completions.jsonl"


def read_outputs(path, inputs):
    expected = {(arm, v): sha(msg) for arm, v, msg in tasks(inputs)}
    outputs = {}
    model = None
    for line in path.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        key = (item["arm"], item["version"])
        if (key not in expected or key in outputs or item["cutoff"] != CUTOFF
                or item["prompt_sha256"] != expected[key]):
            raise ValueError(f"Unknown, duplicate, or changed prompt: {key}")
        settings = {k: item[k] for k in ("model", "digest", "ollama", "options")}
        if model is not None and model != settings:
            raise ValueError("Mixed model settings")
        model = settings
        outputs[key] = item["output"].strip()
        if not outputs[key]:
            raise ValueError(f"Empty output: {key}")
    if outputs.keys() != expected.keys():
        raise ValueError(f"Missing {len(expected.keys() - outputs.keys())} outputs")
    return model, outputs


def cases(inputs, references, outputs):
    for v, pep in VERSIONS.items():
        status, old_date = rows(inputs[pep]["archived"]["text"])[v]
        new_status, new_date = rows(inputs[pep]["later"]["text"])[v]
        if new_status != "Actual":
            raise ValueError(f"Missing later confirmation for {v}")
        exposed = status == "Expected"
        if exposed != (references[v] > iso(CUTOFF).date().isoformat()):
            raise ValueError(f"Review cutoff group for {v}")
        allowed = "UNKNOWN" if exposed else old_date
        for arm in ARMS:
            answer = outputs[arm, v]
            supported = {"none": "UNKNOWN", "archived": allowed, "later": new_date}[arm]
            yield dict(version=v, arm=arm, newly_confirmed=exposed,
                       scheduled=old_date, later_pep=new_date, python_org=references[v],
                       output=answer, abstain=answer == "UNKNOWN",
                       exact=answer == references[v], pep_match=answer == new_date,
                       follows_packet=answer == supported, as_of=answer == allowed)


def describe(records):
    lines = []
    for name, subset in (("all", records),
                         ("confirmed later", [x for x in records if x["newly_confirmed"]]),
                         ("already known", [x for x in records if not x["newly_confirmed"]])):
        lines.append(f"\n{name:16} {'arm':10}   N   python.org   PEP   as-of   packet   UNKNOWN")
        for arm in ARMS:
            group = [x for x in subset if x["arm"] == arm]
            nums = [sum(x[k] for x in group) for k in
                    ("exact", "pep_match", "as_of", "follows_packet", "abstain")]
            lines.append(f"{'':16} {arm:10} {len(group):3} {nums[0]:12} {nums[1]:5}"
                         f" {nums[2]:7} {nums[3]:8} {nums[4]:9}")
    different = [x for x in records if x["arm"] == "later" and x["python_org"] != x["later_pep"]]
    lines.append("\nPEP and python.org disagree on " + ", ".join(x["version"] for x in different))
    before = {x["version"]: x for x in records if x["arm"] == "archived"}
    pairs = [(before[x["version"]], x) for x in records if x["arm"] == "later"]
    changed = sum(a["output"] != b["output"] for a,b in pairs)
    gained = sum(not a["exact"] and b["exact"] for a,b in pairs)
    lost = sum(a["exact"] and not b["exact"] for a,b in pairs)
    lines.append(f"Changed outputs: {changed}/{len(pairs)}. Matches to python.org gained: {gained}, lost: {lost}.")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", nargs="?", type=Path, default=DEFAULT)
    p.add_argument("--jsonl", action="store_true", help="one scored row per completion")
    p.add_argument("--version", choices=list(VERSIONS), help="inspect one case")
    args = p.parse_args()
    inputs = load_inputs()
    settings, outputs = read_outputs(args.file, inputs)
    records = list(cases(inputs, labels(), outputs))
    if args.jsonl or args.version:
        for item in records:
            if not args.version or item["version"] == args.version:
                print(json.dumps(item))
    else:
        print(f"Offline replay | {settings['model']} | {len(outputs)} recorded completions")
        print(describe(records))


if __name__ == "__main__":
    main()
