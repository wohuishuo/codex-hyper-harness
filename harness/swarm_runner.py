"""Portable headless multi-tier Codex subagent wave runner."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from mission_board import connect as board_connect, log_token_usage

TIER_PROFILES = {
    "tier1-architect": ("gpt-6.2-astra", "high"),
    "tier2-builder": ("gpt-6.1-sol", "medium"),
    "tier3-scout": ("gpt-6-luna", "low"),
    "tier3-micro": ("gpt-5.6-luna", "low"),
}

SILENT_PREAMBLE = (
    "[SILENT WORKER DIRECTIVE] Act as a silent execution engine. "
    "No greetings, no lectures, no stale (>30d) leads. "
    "Produce verified artifacts at the exact output path and reply in <= 3 lines.\n\n"
)


def parse_json_events(stdout_text):
    usage = {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0}
    model = ""
    for line in stdout_text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if not model and isinstance(obj.get("model"), str):
            model = obj["model"]
        u = obj.get("usage") or (obj.get("payload") or {}).get("usage")
        if isinstance(u, dict):
            usage["input_tokens"] += int(u.get("input_tokens") or u.get("prompt_tokens") or 0)
            usage["output_tokens"] += int(u.get("output_tokens") or u.get("completion_tokens") or 0)
            details = u.get("input_tokens_details") or {}
            if isinstance(details, dict):
                usage["cached_tokens"] += int(details.get("cached_tokens") or 0)
    return model, usage


def build_exec_command(tier, cwd, output_path, prompt, codex_bin="codex"):
    if tier not in TIER_PROFILES:
        raise ValueError(f"unknown tier: {tier}")
    return [
        codex_bin, "exec", "-p", tier, "-c", "service_tier=default", "-c", "features.fast_mode=false",
        "--skip-git-repo-check", "--json", "-C", str(Path(cwd).resolve()), "-o", str(Path(output_path).resolve()),
        SILENT_PREAMBLE + prompt.strip(),
    ]


def validate_wave_spec(spec):
    tasks = spec.get("tasks") if isinstance(spec, dict) else None
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("wave spec must contain a non-empty 'tasks' list")
    seen = set()
    validated = []
    for idx, item in enumerate(tasks):
        tier = item.get("tier", "tier3-scout")
        if tier not in TIER_PROFILES:
            raise ValueError(f"invalid tier: {tier}")
        out = Path(item["output"]).resolve()
        if str(out).lower() in seen:
            raise ValueError(f"duplicate output path: {out}")
        seen.add(str(out).lower())
        validated.append({
            "id": item.get("id") or f"wave-{idx}",
            "owner": item.get("owner") or "swarm",
            "tier": tier,
            "cwd": str(Path(item.get("cwd") or ".").resolve()),
            "output": str(out),
            "prompt": str(item["prompt"]),
            "timeout": int(item.get("timeout", 300)),
        })
    return validated


def run_one(task, dry_run=False, board_db=None):
    out = Path(task["output"])
    out.parent.mkdir(parents=True, exist_ok=True)
    codex_bin = "codex" if dry_run else (shutil.which("codex") or "codex")
    cmd = build_exec_command(task["tier"], task["cwd"], out, task["prompt"], codex_bin=codex_bin)
    if dry_run:
        return {"id": task["id"], "tier": task["tier"], "status": "dry_run", "cmd_preview": cmd[:-1] + ["<prompt>"]}
    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=task["cwd"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=task["timeout"])
    model, usage = parse_json_events(proc.stdout or "")
    status = "done" if (proc.returncode == 0 and out.is_file() and out.stat().st_size > 0) else "failed"
    with closing(board_connect(board_db)) as db:
        log_token_usage(db, "swarm_runner", task["owner"], task["tier"], model or TIER_PROFILES[task["tier"]][0], task["id"], usage["input_tokens"], usage["output_tokens"], usage["cached_tokens"], time.monotonic() - t0, status, str(out))
    return {"id": task["id"], "tier": task["tier"], "status": status, "usage": usage}


def run_wave(spec_path, max_parallel=4, dry_run=False, board_db=None):
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8-sig"))
    tasks = validate_wave_spec(spec)
    if dry_run:
        results = [run_one(t, dry_run=True, board_db=board_db) for t in tasks]
    else:
        with ThreadPoolExecutor(max_workers=max(1, min(int(max_parallel), len(tasks)))) as pool:
            futs = [pool.submit(run_one, t, False, board_db) for t in tasks]
            results = [f.result() for f in as_completed(futs)]
    return {"total": len(results), "done": sum(1 for r in results if r["status"] in ("done", "dry_run")), "results": results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("wave", "dry-run"):
        sp = sub.add_parser(name)
        sp.add_argument("--spec", required=True)
        if name == "wave":
            sp.add_argument("--max-parallel", type=int, default=4)
            sp.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    print(json.dumps(run_wave(args.spec, getattr(args, "max_parallel", 4), dry_run=(args.cmd == "dry-run" or getattr(args, "dry_run", False))), indent=2))


if __name__ == "__main__":
    main()
