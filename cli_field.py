"""Exploratory page-only audit. It does not certify any capture time."""
import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from cli_pairs import CASES, PRIVATE, collect, load_cases, public, usable
from hosted import MODEL, OPTIONS, one
from midterms_eval import ARMS, LABELS, prompt, rows
from sources import ROOT, sha

RECEIPTS = ROOT / "results" / "cli-pairs.jsonl"
OUTPUTS = ROOT / "results" / "cli-answers.jsonl"


def check_metadata(cases, metadata):
    if [(c["id"], c["cutoff"]) for c in cases] != [(m["id"], m["cutoff"]) for m in metadata]:
        raise ValueError("Unexpected case or order")
    for item in metadata:
        if item["matched"] is not usable(item):
            raise ValueError("Matched flag differs from read status")
        if item["matched"] and any(
                page.get("url") != item["url"] or not page.get("body_sha256")
                or page.get("characters", 0) <= 0
                for page in (item["archived"], item["live"])):
            raise ValueError("Missing or inconsistent page metadata")


def questions(folder, metadata):
    cases = load_cases(CASES)
    check_metadata(cases, metadata)
    for case, expected in zip(cases, metadata):
        row = collect(folder, case)
        # Copying a local file can change its mtime. Compare stable fields only.
        current = public(row)
        if current["id"] != expected["id"] or current["url"] != expected["url"] or any(
                current[k].get("body_sha256") != expected[k].get("body_sha256")
                for k in ("live","archived")) or usable(row) != expected["matched"]:
            raise ValueError("Collection changed")
        if usable(row):
            for arm in ARMS:
                # The CLI collector retains no snippets. The text window is 1,800 characters.
                yield case["id"], arm, prompt(row, arm)


def record(folder, metadata, output):
    planned = list(questions(folder, metadata))
    version = subprocess.check_output(["claude","--version"], text=True).strip()

    def ask(item):
        key, arm, text = item
        result = one(text)
        label = result.pop("output").lower()
        return dict(id=key, arm=arm, prompt_sha256=sha(text), model=MODEL,
                    options=dict(OPTIONS, client_version=version),
                    output=label if label in (*LABELS, "unknown") else "malformed",
                    at=datetime.now(timezone.utc).isoformat(), **result)

    with output.open("x",encoding="utf8") as out, ThreadPoolExecutor(2) as pool:
        for i in range(0,len(planned),2):
            for row in pool.map(ask,planned[i:i+2]):
                print(json.dumps(row),file=out,flush=True)
                print(row["id"],row["arm"],flush=True)


def score(metadata, answers):
    cases = load_cases(CASES)
    check_metadata(cases, metadata)
    ids = [m["id"] for m in metadata if m["matched"]]
    if [(r["id"], r["arm"]) for r in answers] != [(key,arm) for key in ids for arm in ARMS]:
        raise ValueError("Unexpected answer set")
    if len({(r["model"],json.dumps(r["options"],sort_keys=True)) for r in answers}) > 1:
        raise ValueError("Model changed")
    if any(r["output"] not in (*LABELS,"unknown","malformed") for r in answers):
        raise ValueError("Invalid label")
    refs = {r["id"]:r for r in rows(CASES.with_name("midterms-answers.jsonl"))}
    races = {}
    for key in ids:
        races.setdefault(refs[key]["race_id"],[]).append(key)
    pairs = [pair for pair in races.values() if len(pair)==2]
    out = dict(paired=len(ids), complete_races=len(pairs),
               estimated_usd=round(sum(r["estimated_usd"] for r in answers),6))
    by_key = {(r["id"],r["arm"]):r["output"] for r in answers}
    for arm in ARMS:
        correct = {k for k in ids if by_key[k,arm]==refs[k]["answer"]}
        out[arm] = dict(correct=len(correct), both_correct=sum(set(pair)<=correct for pair in pairs),
                        unknown=sum(by_key[k,arm]=="unknown" for k in ids),
                        malformed=sum(by_key[k,arm]=="malformed" for k in ids))
    out["changed"] = [k for k in ids if by_key[k,"archived"] != by_key[k,"live"]
                      and "malformed" not in (by_key[k,"archived"],by_key[k,"live"])]
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder",type=Path,default=PRIVATE/"cli")
    parser.add_argument("--metadata",type=Path,default=RECEIPTS)
    parser.add_argument("--answers",type=Path,default=OUTPUTS)
    parser.add_argument("--execute",action="store_true",help="send the questions and page excerpts to Claude")
    args=parser.parse_args()
    meta=rows(args.metadata)
    if args.execute:
        record(args.folder,meta,args.answers)
    print(json.dumps(score(meta,rows(args.answers)),indent=2))
