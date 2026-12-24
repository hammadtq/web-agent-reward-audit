"""Reproduce the public inputs or verify bundled files. No API keys are used."""
import argparse
import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CUTOFF = "2026-04-06T23:59:59Z"
# Last change to each file at the two points in time, in python/peps.
PINS = {
    "0719": {"archived": ("0514eb94ad754ce5e970fd9951811c833989b03e", "2026-02-03T22:14:17Z"),
             "later": ("227e111a01246a83de569e0053ddfcf6a978c5e6", "2026-10-26T09:17:51Z")},
    "0745": {"archived": ("0514eb94ad754ce5e970fd9951811c833989b03e", "2026-02-03T22:14:17Z"),
             "later": ("0a09194432d34261af7e4be7f348a8c58af7eda8", "2026-12-15T21:29:04Z")},
}
VERSIONS = {**{f"3.13.{i}": "0719" for i in range(10, 17)},
            **{f"3.14.{i}": "0745" for i in range(1, 12)}}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def iso(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def paper_url(pep, commit):
    return f"https://raw.githubusercontent.com/python/peps/{commit}/peps/pep-{pep}.rst"


def release_url(version):
    return f"https://www.python.org/downloads/release/python-{version.replace('.', '')}/"


def section(text):
    """Retain both headings. A single row without its heading is ambiguous."""
    marker = ".. release schedule: bugfix"
    stop = ".. release schedule: ends"
    if text.count(marker) != 1 or stop not in text.split(marker)[1]:
        raise ValueError("Missing or ambiguous schedule")
    return text.split(marker)[1].split(stop)[0].strip()


def rows(block):
    status, entries = None, {}
    for line in block.splitlines():
        if line in ("Actual:", "Expected:"):
            status = line[:-1]
        # Match only a final version, never a release candidate.
        match = re.fullmatch(r"- (3\.\d+\.\d+): [A-Za-z]+, (\d{4}-\d{2}-\d{2})", line)
        if match:
            version, raw = match.groups()
            if not status or version in entries:
                raise ValueError("Missing heading or duplicate version")
            entries[version] = (status, date.fromisoformat(raw).isoformat())
    return entries


def release_date(html):
    match = re.search(r"<strong>Release date:</strong>\s+([A-Za-z]+)\.? (\d+), (\d{4})", html)
    if not match:
        raise ValueError("Cannot find release date")
    month, day, year = match.groups()
    months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
    return date(int(year), months.index(month[:3].lower())+1, int(day)).isoformat()


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": "Jevlin-PEP-audit/1.0"}), timeout=40) as r:
        if r.geturl() != url:
            raise ValueError(f"Unexpected redirect for {url}")
        return r.read().decode("utf-8")


def load_inputs():
    captures = json.loads((DATA / "snapshots.json").read_text(encoding="utf-8"))
    for pep, revisions in PINS.items():
        for arm, (commit, when) in revisions.items():
            item = captures[pep][arm]
            if (item["url"] != paper_url(pep, commit) or item["committed_at"] != when
                    or item["sha256"] != sha(item["text"])
                    or (iso(when) < iso(CUTOFF)) != (arm == "archived")):
                raise ValueError(f"Invalid source metadata for {pep} {arm}")
            parsed = rows(item["text"])
            for version, source in VERSIONS.items():
                if source == pep and version not in parsed:
                    raise ValueError(f"Missing {version} in {arm}")
    return captures


def labels():
    records = [json.loads(x) for x in (DATA / "labels.jsonl").read_text().splitlines()]
    if (len(records) != len(VERSIONS) or {x["version"] for x in records} != VERSIONS.keys()
            or any(x["url"] != release_url(x["version"]) for x in records)):
        raise ValueError("Invalid label set")
    return {x["version"]: date.fromisoformat(x["date"]).isoformat() for x in records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-online", action="store_true",
                        help="check four fixed Git revisions and 18 Python release pages")
    args = parser.parse_args()
    inputs, references = load_inputs(), labels()
    if args.verify_online:
        for versions in inputs.values():
            for snap in versions.values():
                if section(fetch(snap["url"])) != snap["text"]:
                    raise ValueError(f"Source changed: {snap['url']}")
        for v, reference in references.items():
            if release_date(fetch(release_url(v))) != reference:
                raise ValueError(f"Release label changed: {v}")
    print("Verified 4 schedule sections and 18 labels " +
          ("against upstream." if args.verify_online else "locally."))
    for v, p in VERSIONS.items():
        actual, day = rows(inputs[p]["later"]["text"])[v]
        if actual != "Actual":
            raise ValueError(f"Unconfirmed later entry for {v}")
        if day != references[v]:
            print(f"{v}  PEP {day}  python.org {references[v]}")


if __name__ == "__main__":
    main()
