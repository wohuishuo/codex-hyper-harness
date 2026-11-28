"""Portable zero-token supervisor & anti-slacking auditor."""
import argparse
from contextlib import closing
import json
import time

from mission_board import connect as board_connect, summary


def pulse(db_path=None):
    with closing(board_connect(db_path)) as db:
        now = time.time()
        stalled = [dict(r) for r in db.execute("SELECT id, owner, title, updated_at FROM tasks WHERE lane='in_progress' AND updated_at < ?", (now - 900,))]
        for s in stalled:
            with db:
                db.execute(
                    """INSERT INTO agent_health(owner, status, active_task_id, slacking_reason, updated_at)
                       VALUES(?,?,?,?,?)
                       ON CONFLICT(owner) DO UPDATE SET slacking_reason=excluded.slacking_reason, updated_at=excluded.updated_at""",
                    (s["owner"], "stalled", s["id"], f"task {s['id']} idle > 15m", now),
                )
        sm = summary(db)
    return {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "stalled": stalled, "counts": sm["counts"], "ESCALATION_NEEDED": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pulse")
    args = p.parse_args()
    if args.cmd == "pulse":
        res = pulse()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        print(f"ESCALATION_NEEDED: {str(res['ESCALATION_NEEDED']).lower()}")


if __name__ == "__main__":
    main()
