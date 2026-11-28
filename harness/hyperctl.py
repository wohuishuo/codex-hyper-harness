"""Portable unified multi-domain CLI & interactive terminal cockpit."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sys
import time

import mission_board
import priority_build_queue as pbq
import supervisor
import swarm_runner

ROOT = Path(__file__).resolve().parents[1]


def state_dir():
    return mission_board.state_dir()


def domains_dir():
    env = os.getenv("CODEX_DOMAINS_DIR")
    return Path(env).resolve() if env else (ROOT / "domains")


def active_domain_file():
    return state_dir() / "active-domain.json"


def _c(code, text):
    return f"\x1b[{code}m{text}\x1b[0m" if sys.stdout.isatty() else str(text)


def list_domains():
    d = domains_dir()
    if not d.is_dir():
        return []
    return [json.loads(p.read_text(encoding="utf-8-sig")) for p in sorted(d.glob("*.json"))]


def get_active_domain():
    af = active_domain_file()
    if af.is_file():
        try:
            name = json.loads(af.read_text(encoding="utf-8-sig")).get("name", "competition")
            p = domains_dir() / f"{name}.json"
            if p.is_file():
                return json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    p = domains_dir() / "competition.json"
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else {"name": "competition", "display_name": "Default", "roles": {}, "kpis": []}


def use_domain(name, seed=False):
    p = domains_dir() / f"{name}.json"
    if not p.is_file():
        raise ValueError(f"unknown domain: {name}")
    cfg = json.loads(p.read_text(encoding="utf-8-sig"))
    af = active_domain_file()
    af.parent.mkdir(parents=True, exist_ok=True)
    af.write_text(json.dumps({"name": name, "switched_at": time.time()}, indent=2), encoding="utf-8")
    seeded = 0
    if seed:
        with closing(mission_board.connect()) as db:
            for t in cfg.get("starter_tasks", []):
                if mission_board.add_task(
                    db, t["id"], t["owner"], t["title"], t.get("category", "algorithm"),
                    t.get("lane", "ready"), int(t.get("priority", 20)), t.get("model_tier", "tier2-builder"),
                    t["action"], t["acceptance"],
                ):
                    seeded += 1
    return cfg, seeded


def print_status():
    dom = get_active_domain()
    with closing(mission_board.connect()) as db:
        sm = mission_board.summary(db)
    print(_c("1;36", f"=== hyperctl · Domain: {dom['name']} ({dom.get('display_name','')}) ==="))
    print("Kanban:", " | ".join(f"{k}={v}" for k, v in sm["counts"].items()))
    print("Fleet :", f"{len(sm['fleet'])} tracked agents")


def print_board(lane=None):
    with closing(mission_board.connect()) as db:
        sm = mission_board.summary(db)
    for l in ([lane] if lane else ["ready", "in_progress", "needs_human", "waiting", "backlog", "done"]):
        items = sm["by_lane"].get(l, [])
        print(_c("1;34", f"[{l}] ({len(items)})"))
        for t in items[:10]:
            print(f"  P{t['priority']:02d} {t['owner']:16} | {t['model_tier']:15} | {t['id']} — {t['title']}")


def interactive_shell():
    print_status()
    print("Commands: status | board [lane] | pulse | domain list|use <name>|seed <name> | quit")
    while True:
        try:
            line = input(_c("1;32", "hyperctl> ")).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].lower()
        if cmd in ("quit", "exit", "q"):
            break
        elif cmd == "status":
            print_status()
        elif cmd == "board":
            print_board(parts[1] if len(parts) > 1 else None)
        elif cmd == "pulse":
            print(json.dumps(supervisor.pulse(), indent=2))
        elif cmd == "domain":
            sub = parts[1] if len(parts) > 1 else "list"
            if sub == "list":
                cur = get_active_domain()["name"]
                for d in list_domains():
                    print(f"{'*' if d['name']==cur else ' '} {d['name']} - {d.get('display_name','')}")
            elif sub in ("use", "seed") and len(parts) > 2:
                cfg, seeded = use_domain(parts[2], seed=(sub == "seed"))
                print(f"Switched to {cfg['name']} (seeded={seeded})")


def main():
    if len(sys.argv) == 1 and sys.stdout.isatty():
        interactive_shell()
        return
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    bd = sub.add_parser("board")
    bd.add_argument("--lane")
    sub.add_parser("pulse")
    sub.add_parser("builds")
    sub.add_parser("shell")

    wv = sub.add_parser("wave")
    wv.add_argument("--spec", required=True)
    wv.add_argument("--max-parallel", type=int, default=4)
    wv.add_argument("--dry-run", action="store_true")

    dm = sub.add_parser("domain")
    dm_sub = dm.add_subparsers(dest="dom_cmd", required=True)
    dm_sub.add_parser("list")
    dm_sub.add_parser("show")
    du = dm_sub.add_parser("use")
    du.add_argument("name")
    ds = dm_sub.add_parser("seed")
    ds.add_argument("name")

    args = p.parse_args()
    if args.cmd == "status":
        print_status()
    elif args.cmd == "board":
        print_board(args.lane)
    elif args.cmd == "pulse":
        print(json.dumps(supervisor.pulse(), indent=2))
    elif args.cmd == "builds":
        with closing(pbq.connect()) as db:
            print(json.dumps([dict(r) for r in db.execute("SELECT id,state,priority,rc FROM jobs ORDER BY priority ASC, id ASC")]))
    elif args.cmd == "shell":
        interactive_shell()
    elif args.cmd == "wave":
        print(json.dumps(swarm_runner.run_wave(args.spec, args.max_parallel, dry_run=args.dry_run), indent=2))
    elif args.cmd == "domain":
        if args.dom_cmd == "list":
            cur = get_active_domain()["name"]
            for d in list_domains():
                print(f"{'*' if d['name']==cur else ' '} {d['name']} | {d.get('display_name','')}")
        elif args.dom_cmd == "show":
            print(json.dumps(get_active_domain(), indent=2))
        elif args.dom_cmd in ("use", "seed"):
            cfg, seeded = use_domain(args.name, seed=(args.dom_cmd == "seed"))
            print(json.dumps({"domain": cfg["name"], "seeded": seeded}))


if __name__ == "__main__":
    main()
