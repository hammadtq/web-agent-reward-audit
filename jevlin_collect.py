"""Freeze one dated search, then compare reads of its first URL. Dry run by default."""

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

PRIVATE = Path(__file__).resolve().parent / "private"
LIMIT_CHARS = 10_000


def utc(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


def cutoff(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def load_cases(path):
    cases = []
    seen = set()
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            case = {k: raw[k] for k in ("id", "question", "query", "cutoff")}
            if not all(isinstance(v, str) and v.strip() for v in case.values()):
                raise ValueError
            when = cutoff(case["cutoff"])
            if (utc(when) != case["cutoff"] or when >= datetime.now(timezone.utc)
                    or len(case["query"].encode()) > 4096 or case["id"] in seen):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Invalid case or repeated id on line {n}") from None
        cases.append(case)
        seen.add(case["id"])
    if not cases:
        raise ValueError("No cases in input")
    return cases


def receipt(response):
    usage = response.usage
    return dict(retrieved_at=utc(datetime.now(timezone.utc)),
                cost_micros=usage.cost_micros if usage else None,
                cache_hit=usage.cache_hit if usage else None)


def search(worker, case):
    reply = worker.search(case["query"], view="merged", max_results=6, use="evaluation")
    trace = dict(receipt(reply), status="unverified", results=[])
    when = cutoff(case["cutoff"])
    if (reply.as_of != when or not reply.filters_applied
            or reply.filters_applied.source != "key" or reply.filters_applied.cutoff != when):
        return trace
    # The merged list fixes rank and URL only. Never transfer a citation timestamp
    # to a different excerpt just because it came from the same URL.
    verified = {}
    for candidate in reply.candidates:
        if candidate.status == "ok":
            for c in candidate.citations:
                if c.saved_at and c.saved_at <= when and (not c.published or c.published <= when):
                    if c.url not in verified or (not verified[c.url].snippet and c.snippet):
                        verified[c.url] = c
    for r in reply.merged:
        c = verified.get(r.url)
        trace["results"].append(dict(
            url=r.url, title=c.title if c else "", snippet=c.snippet if c else "",
            snippet_source="citation" if c and c.snippet else None,
            saved_at=utc(c.saved_at) if c else None, published=utc(c.published) if c else None))
    if not reply.merged:
        trace["status"] = "missing"
    else:
        first = reply.merged[0]
        parts = urlsplit(first.url)
        if (parts.scheme in ("http", "https") and parts.hostname and parts.username is None
                and first.url in verified and (not first.published or first.published <= when)):
            trace["status"] = "ok"
    return trace


def read(client, url, when):
    # Only the dated client has a pinned key. No live request ever receives it.
    opts = {"use": "evaluation"} if when else {}
    reply = client.fetch([url], max_chars=LIMIT_CHARS, **opts)
    trace = dict(receipt(reply), status="unverified")
    if reply.as_of != when or len(reply.pages) != 1:
        return trace
    page = reply.pages[0]
    trace.update(url=page.url, saved_at=utc(page.saved_at), published=utc(page.published),
                 saved_precision=page.saved_precision, saved_basis=page.saved_basis)
    if page.status != "ok" or not (page.text or "").strip():
        trace.update(status="missing", reason=page.reason or page.status)
    elif page.url != url:
        trace["reason"] = "url_mismatch"
    elif when and (not page.saved_at or page.saved_at > when
                   or (page.published and page.published > when)):
        trace["reason"] = "unverified_capture"
    else:
        trace.update(status="ok", text=page.text, truncated=page.next_offset is not None,
                     attribution=dict(page.attribution or {}))
    return trace


def attempt(sdk, fn, *args):
    try:
        return fn(*args)
    except sdk.SnapshotGuardError:
        return {"status": "unverified", "reason": "snapshot_guard"}
    except (sdk.JevlinError, ValueError) as exc:
        # Never include request/response bodies, client objects, or exception text.
        return {"status": "error", "reason": type(exc).__name__}


def collect(sdk, trainer, case, with_live=False):
    row = dict(case, url=None, archived={"status": "skipped"}, live={"status": "skipped"})
    expiry = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=10)
    minted = trainer.run_keys.mint(
        as_of=case["cutoff"], expires_at=expiry, scopes=["search", "read"],
        budget={"searches": 1, "reads": 1, "spend_micros": 25_000},
        label="Temporal leakage audit", return_secret=True)
    try:
        if not minted.secret:
            raise RuntimeError("No worker credential")
        worker = sdk.Client(key=minted.secret, pinned_as_of=case["cutoff"],
                            retry=sdk.RetryPolicy(max_total_wait_s=0))
        row["search"] = attempt(sdk, search, worker, case)
        if row["search"].get("results"):
            row["url"] = row["search"]["results"][0]["url"]
        if row["search"]["status"] == "ok":
            row["archived"] = attempt(sdk, read, worker, row["url"], cutoff(case["cutoff"]))
    finally:
        trainer.run_keys.revoke(minted.info.id)
    # A live control is independent of archive coverage. Never use it as a fallback.
    if with_live and row["search"]["status"] == "ok":
        row["live"] = attempt(sdk, read, trainer, row["url"], None)
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path, help="JSONL with id, question, query and cutoff")
    parser.add_argument("--limit", type=int, help="process only the first N cases")
    parser.add_argument("--execute", action="store_true", help="enable billable API calls")
    parser.add_argument("--with-live", action="store_true", help="include a separate live read")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    try:
        cases = load_cases(args.cases)[:args.limit]
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    price = 0.008 if args.with_live else 0.006
    print(f"For {len(cases)} case(s), plan for one dated search and one archived read"
          f"{' plus one live read' if args.with_live else ''} per case. "
          f"Estimated uncached cost ${price * len(cases):.3f}.")
    if not args.execute:
        print("Dry run. No requests sent. Read JEVLIN.md before using --execute.")
        return 0
    if not os.environ.get("JEVLIN_API_KEY"):
        parser.error("Set JEVLIN_API_KEY for the evaluator before using --execute")
    try:
        import jevlin
    except ImportError:
        parser.error("Install jevlin==0.3.0 for --execute")
    errors = 0
    try:
        trainer = jevlin.Client(retry=jevlin.RetryPolicy(max_total_wait_s=0))
        PRIVATE.mkdir(mode=0o700, exist_ok=True)
        if PRIVATE.is_symlink():
            parser.error("Refusing a linked private directory")
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                         dir=PRIVATE, prefix="jevlin-", suffix=".jsonl") as out:
            print(f"Private collection in private/{Path(out.name).name}", flush=True)
            for case in cases:
                row = collect(jevlin, trainer, case, args.with_live)
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                out.flush()
                statuses = [row[k]["status"] for k in ("search", "archived", "live")]
                print("search / archived / live:", *statuses)
                errors += any(s in ("error", "unverified") for s in statuses)
    except Exception as exc:
        print(f"Stopped ({type(exc).__name__}). Check run-key status before retrying.",
              file=sys.stderr)
        return 1
    return int(errors > 0)


if __name__ == "__main__":
    sys.exit(main())
