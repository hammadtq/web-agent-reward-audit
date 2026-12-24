"""Reconstruct the paired questions and compare them to the two included files."""

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
BASE = (
    "https://huggingface.co/datasets/JevlinAI/us-midterms-2026-supersearch-results/"
    "resolve/5898c9071a451b02c8f6f39c31371931dc598fcb/"
)
SHA256 = {
    "ap_calls.jsonl": "4a44da4bb9abded4f547c8abcc3d44eb0786f92906c93967539de44c714341ee",
    "races.jsonl": "6cea2fc196f3351476bd869e8b0647a939dfd4ddb04d81bcecf3aa970dfd13f5",
}


def read_source(name, key, folder):
    if folder is None:
        with urlopen(BASE + name, timeout=30) as response:
            data = response.read()
    else:
        data = (folder / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256[name]:
        raise ValueError(f"Unexpected source bytes for {name}")
    return {row[key]: row for row in map(json.loads, data.splitlines())}


def selected(races, calls):
    used_states = set()
    for office in ("senate", "governor", "house"):
        count = 0
        for key, call in sorted(calls.items()):
            race = races[key]
            if race["office"] != office or race["state"] in used_states:
                continue
            if not call["ap_url"].startswith(
                "https://apnews.com/projects/elections-2026/"
            ):
                continue
            instant = datetime.fromisoformat(call["ap_call_time"]).astimezone(
                timezone.utc
            )
            delay = instant - datetime.fromisoformat(race["poll_close_et"])
            if timedelta(hours=4) <= delay <= timedelta(hours=48):
                yield race, call["ap_url"], instant
                used_states.add(race["state"])
                count += 1
                if count == 2:
                    break
        if count != 2:
            raise ValueError(f"Expected two races for {office}")


def utc(value):
    return value.isoformat().replace("+00:00", "Z")


def examples(races, calls):
    rows = []
    for race, url, instant in selected(races, calls):
        office = race["office"]
        if office == "senate":
            state = race["name"].removesuffix(" U.S. Senate")
            contest = f"the U.S. Senate seat in {state}"
        elif office == "governor":
            state = race["name"].removesuffix(" governor")
            contest = f"governor of {state}"
        else:
            state, district = (
                race["name"].split(" congressional district")[0].rsplit(" ", 1)
            )
            contest = (
                f"the U.S. House seat in {state}'s {district} congressional district"
            )
        hour = (instant + timedelta(minutes=30)).replace(minute=0, second=0)
        for offset in (-90, 90):
            cutoff = hour + timedelta(minutes=offset)
            stamp = utc(cutoff)
            key = hashlib.sha256(f"{race['id']} {stamp}".encode()).hexdigest()[:12]
            rows.append(
                (
                    {
                        "id": key,
                        "question": f"By {stamp}, had the Associated Press called "
                        f"the 2026 general election for {contest}?",
                        "query": f"Associated Press 2026 general election {race['name']} results",
                        "cutoff": stamp,
                    },
                    {
                        "id": key,
                        "answer": "called" if instant <= cutoff else "not_called",
                        "race_id": race["id"],
                        "ap_call_time": utc(instant),
                        "ap_url": url,
                    },
                )
            )
    return sorted(rows, key=lambda pair: pair[0]["id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--online", action="store_true", help="Fetch two pinned public JSONL files"
    )
    source.add_argument(
        "--source-dir", type=Path, help="Read a local copy of the pinned files"
    )
    args = parser.parse_args()
    races = read_source("races.jsonl", "id", args.source_dir)
    calls = read_source("ap_calls.jsonl", "race_id", args.source_dir)
    rows = examples(races, calls)
    for i, name in enumerate(("midterms.jsonl", "midterms-answers.jsonl")):
        saved = (HERE / name).read_text(encoding="utf-8").splitlines()
        if list(map(json.loads, saved)) != [pair[i] for pair in rows]:
            raise SystemExit(f"Mismatch in {name}")
    print(
        f"Verified {len(rows)} questions and answers against {len(calls)} source calls."
    )


if __name__ == "__main__":
    main()
