"""Repeat the pilot with Claude Code. No network or account use without --execute."""
import argparse
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from pilot import tasks
from sources import CUTOFF, load_inputs, sha

MODEL = "claude-sonnet-5-5"
SYSTEM = "Answer only the user question. Use no tools."
BUDGET = "0.03"
SETTINGS = '{"disableAllHooks":true,"autoMemoryEnabled":false}'
OPTIONS = dict(client="Claude Code", effort="low", system=SYSTEM, tools=[], budget_usd=BUDGET)


def command(model):
    return ["claude", "-p", "--model", model, "--effort", "low", "--tools", "",
            "--disable-slash-commands", "--system-prompt", SYSTEM, "--setting-sources", "",
            "--strict-mcp-config", "--no-session-persistence", "--no-chrome", "--settings",
            SETTINGS, "--max-budget-usd", BUDGET, "--output-format", "json"]


def check_response(reply, model):
    if (reply.get("is_error") or reply.get("subtype") != "success"
            or reply.get("num_turns") != 1 or reply.get("permission_denials")):
        raise ValueError("Single-turn inference failed. Check account access and usage.")
    if set(reply["modelUsage"]) != {model}:
        raise ValueError("Model has changed. Start a separate experiment.")
    usage = reply["usage"]
    if any(usage.get("server_tool_use", {}).values()):
        raise ValueError("Unexpected server tool")
    output = reply["result"].strip()
    if not output:
        raise ValueError("Empty response")
    counts = {k: usage.get(k, 0) for k in ("input_tokens", "output_tokens",
              "cache_read_input_tokens", "cache_creation_input_tokens")}
    return dict(output=output, usage=counts, estimated_usd=reply["total_cost_usd"])


def one(message, model=MODEL):
    with tempfile.TemporaryDirectory() as cwd:
        run = subprocess.run(command(model), cwd=cwd, capture_output=True, input=message,
                             text=True, timeout=90, env=dict(os.environ, JEVLIN_TRACE="off"))
    if run.returncode:
        raise RuntimeError("Claude Code call failed. Check claude auth status or model access.")
    return check_response(json.loads(run.stdout), model)


def record(path, model=MODEL, workers=1, resume=False):
    planned = list(tasks(load_inputs()))
    client_version = subprocess.check_output(["claude", "--version"], text=True).strip()
    config = dict(model=model, digest=None, ollama=None,
                  options=dict(OPTIONS, client_version=client_version))
    def header(item):
        arm, version, message = item
        return dict(arm=arm, version=version, cutoff=CUTOFF, prompt_sha256=sha(message), **config)

    def ask(item):
        result = one(item[2], model)
        return dict(header(item), at=datetime.now(timezone.utc).isoformat(), **result)

    start = 0
    if resume:
        previous = [json.loads(line) for line in path.read_text().splitlines()]
        for i, row in enumerate(previous):
            if i >= len(planned) or not row["output"].strip() or any(
                    row.get(k) != v for k, v in header(planned[i]).items()):
                raise ValueError("Existing rows differ from the planned run.")
        start = len(previous)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if resume else "x", encoding="utf8") as out, ThreadPoolExecutor(workers) as pool:
        # Submit only the current window. A failure stops subsequent paid work.
        for idx in range(start, len(planned), workers):
            for n, row in enumerate(pool.map(ask, planned[idx:idx+workers]), idx+1):
                print(json.dumps(row), file=out, flush=True)
                print(f"{n}/{len(planned)} {row['arm']} {row['version']}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--out", type=Path, default=Path("private/claude.jsonl"))
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    parser.add_argument("--execute", action="store_true", help="use your Claude account")
    parser.add_argument("--resume", action="store_true", help="continue a partial file")
    args = parser.parse_args()
    if args.execute:
        record(args.out, args.model, args.workers, args.resume)
    else:
        print(f"Dry run. {len(list(tasks(load_inputs())))} separate {args.model} questions.")
        print(f"Claude Code sets --max-budget-usd {BUDGET} per session. Check usage before --execute.")
