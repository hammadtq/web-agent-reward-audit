"""Compare Jevlin CLI response modes. Do not infer a capture time from a cutoff."""
import argparse
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from jevlin_collect import LIMIT_CHARS, PRIVATE, cutoff, load_cases, utc
from midterms_eval import eligible, paired
from sources import ROOT, sha

CASES = ROOT / "cases" / "midterms.jsonl"
MODES = ("search", "archived", "live")


def request(folder, case, mode, url=None, execute=False):
    path = folder / f"{case['id']}-{mode}.json"
    if mode == "search":
        body = dict(version=1, query=case["query"], tier="balanced",
                    merged_limit=6, max_results=6, view="full")
    else:
        body = dict(version=1, pages=[dict(url=url)], max_chars=LIMIT_CHARS)
    if mode != "live":
        body.update(as_of=case["cutoff"], use="evaluation")
    if not path.exists():
        if not execute:
            raise FileNotFoundError(path.name)
        proc = subprocess.run(["jevlin", "search" if mode == "search" else "fetch", "--stdin"],
                              input=json.dumps(body), capture_output=True, text=True, timeout=90,
                              env=dict(os.environ, JEVLIN_TRACE="off"))
        reply = json.loads(proc.stdout)
        if not reply.get("ok"):
            raise RuntimeError(f"Jevlin {mode}: {reply.get('code')} ({reply.get('action')})")
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            out.write(proc.stdout)
    envelope = json.loads(path.read_text())
    if not envelope.get("ok") or envelope["command"] != ("search" if mode == "search" else "fetch"):
        raise ValueError("Invalid receipt")
    r = envelope["result"]
    if r.get("as_of") != body.get("as_of"):
        raise ValueError("Wrong response cutoff")
    if mode == "search" and r["filters_applied"]["as_of"]["cutoff"] != case["cutoff"]:
        raise ValueError("Wrong search filter")
    return r, dict(cost_micros=r.get("usage", {}).get("cost_micros"),
                   retrieved_at=utc(datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)))


def collect(folder, case, execute=False):
    row = dict(case, url=None, archived={"status":"skipped"}, live={"status":"skipped"})
    r, receipt = request(folder, case, "search", execute=execute)
    hits = r.get("merged") or []
    search = row["search"] = dict(receipt, results=[], status="missing")
    if not hits:
        return row
    url = row["url"] = hits[0]["url"]
    parts = urlsplit(url)
    if parts.scheme not in ("https","http") or not parts.hostname or parts.username is not None:
        raise ValueError("Invalid first URL")
    citations = [c for a in (r.get("candidates") or []) if a.get("status")=="ok"
                 for c in (a.get("citations") or []) if c.get("url") == url]
    verified = next((c for c in citations if eligible(c,cutoff(case["cutoff"]))), None)
    first = verified or (citations[0] if citations else {})
    published = first.get("published")
    search["results"].append(dict(url=url, published=published, saved_at=first.get("saved_at")))
    search["status"] = "ok"
    for stamp in (published, hits[0].get("published"), first.get("saved_at")):
        if stamp and datetime.fromisoformat(stamp) > cutoff(case["cutoff"]):
            search["status"]="late_metadata"
            return row
    for mode in ("archived","live"):
        r, receipt = request(folder, case, mode, url, execute)
        pages = r.get("pages") or []
        page = pages[0] if len(pages)==1 else {}
        status = "missing"
        if page.get("status") == "ok" and (page.get("content") or "").strip():
            status = "ok" if page.get("url")==url else "changed_url"
        if mode=="archived":
            for stamp in (page.get("published"),page.get("saved_at")):
                if stamp and datetime.fromisoformat(stamp) > cutoff(case["cutoff"]):
                    status="late_metadata"
        row[mode]=dict(receipt, url=page.get("url"), status=status, text=page.get("content",""),
                       saved_at=page.get("saved_at"), published=page.get("published"),
                       reason=page.get("reason"))
    return row


def usable(row):
    return all(row[k]["status"] == "ok" for k in MODES)


def public(row):
    # No page bodies, snippets, account IDs, handles, or request IDs.
    def metadata(section):
        return {k:v for k,v in section.items() if k not in ("text","results")}
    out = dict(id=row["id"], cutoff=row["cutoff"], url=row["url"], matched=usable(row),
               timestamp_checks=paired(row))
    for mode in MODES:
        out[mode] = metadata(row[mode])
        if mode=="search":
            first=(row[mode].get("results") or [{}])[0]
            out[mode].update(saved_at=first.get("saved_at"), published=first.get("published"))
        elif row[mode].get("text"):
            out[mode].update(characters=len(row[mode]["text"]), body_sha256=sha(row[mode]["text"]))
    return out


def summary(receipts):
    keys=[r[k] for r in receipts for k in MODES if r[k]["status"]!="skipped"]
    return dict(cases=len(receipts), pairs=sum(r["matched"] for r in receipts),
                timestamp_checks=sum(r["timestamp_checks"] for r in receipts),
                cost_micros=sum(k.get("cost_micros") or 0 for k in keys),
                unknown_charges=sum(k.get("cost_micros") is None for k in keys))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",default=PRIVATE/"cli",type=Path)
    p.add_argument("--execute",action="store_true",help="spend Jevlin credit on missing responses")
    p.add_argument("--audit",action="store_true",help="use only existing private responses")
    p.add_argument("--metadata",type=Path,help="save a new public metadata file")
    args=p.parse_args()
    if args.execute and args.audit:
        p.error("Choose either --execute or --audit.")
    if not args.execute and not args.audit:
        print("Dry run. Up to 12 dated searches and 24 reads. Estimated $0.096 uncached.")
    else:
        if args.folder.is_symlink():
            p.error("Choose a private directory.")
        if args.execute:
            args.folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        results=[]
        for case in load_cases(CASES):
            item=public(collect(args.folder,case,args.execute))
            results.append(item)
            print(item["id"],*[item[k]["status"] for k in MODES],flush=True)
        if args.metadata:
            with args.metadata.open("x") as out:
                for item in results:
                    print(json.dumps(item),file=out)
        print(json.dumps(summary(results)))
