"""Bounded Stop / SubagentStop anti-slacking & [CODEX_NEXT] continuation hook."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time


def state_db():
    env = os.getenv("CODEX_HOOK_STATE_DB")
    return Path(env) if env else Path(__file__).with_name("continuations.sqlite3")


def board_db():
    env = os.getenv("CODEX_MISSION_BOARD_DB")
    return Path(env) if env else (Path(__file__).resolve().parents[1] / "state/mission_board.sqlite3")


def claim_action(event, action):
    session = event.get("session_id")
    if not session:
        return bool(action) and not event.get("stop_hook_active")
    db_file = state_db()
    if not action and not db_file.exists():
        return False
    db_file.parent.mkdir(parents=True, exist_ok=True)
    scope = json.dumps([session, event["hook_event_name"], event.get("agent_id")])
    with closing(sqlite3.connect(db_file, timeout=2)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS recent (scope TEXT, digest BLOB, seen INTEGER, PRIMARY KEY (scope, digest))")
        if not action:
            db.execute("DELETE FROM recent WHERE scope = ?", (scope,))
            return False
        digest = hashlib.sha256(" ".join(action.split()).encode("utf-8")).digest()
        inserted = db.execute("INSERT OR IGNORE INTO recent VALUES (?, ?, ?)", (scope, digest, time.time_ns()))
        return inserted.rowcount == 1


def _claim_ticket_nudge(session, ticket_key, max_nudges=2):
    db_file = state_db()
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_file, timeout=1)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS ticket_nudges (owner TEXT, token TEXT, count INTEGER, last_at REAL, PRIMARY KEY (owner, token))")
        row = db.execute("SELECT count FROM ticket_nudges WHERE owner=? AND token=?", (session, ticket_key)).fetchone()
        cnt = int(row[0]) if row else 0
        if cnt >= max_nudges:
            return False
        db.execute("INSERT OR REPLACE INTO ticket_nudges VALUES (?, ?, ?, ?)", (session, ticket_key, cnt + 1, time.time()))
        return True


def continuation(event):
    if not isinstance(event, dict):
        return {}
    ev = event.get("hook_event_name")
    if ev not in {"Stop", "SubagentStop"} or event.get("permission_mode") == "plan":
        return {}
    session = event.get("session_id")
    message = event.get("last_assistant_message")
    lines = message.rstrip().splitlines() if isinstance(message, str) else []
    line = lines[-1] if lines else ""
    prefix = "[CODEX_NEXT] "
    action = line.removeprefix(prefix).strip() if line.startswith(prefix) else ""
    if action:
        if not claim_action(event, action):
            return {}
        return {"decision": "block", "reason": "Continue the concrete next step in [CODEX_NEXT] and ship a real artifact."}
    claim_action(event, "")
    if ev == "Stop" and session and not event.get("stop_hook_active"):
        bdb = board_db()
        if bdb.exists():
            try:
                with closing(sqlite3.connect(f"file:{bdb}?mode=ro", uri=True, timeout=0.8)) as db:
                    row = db.execute("SELECT id FROM tasks WHERE owner=? AND lane='in_progress' AND updated_at < ? LIMIT 1", (session, time.time() - 120)).fetchone()
                    if row and _claim_ticket_nudge(session, f"board:{row[0]}", max_nudges=2):
                        return {"decision": "block", "reason": f"Task {row[0]} is still in_progress. Ship an artifact or park human blocker."}
            except Exception:
                pass
    return {}


def main():
    try:
        event = json.load(sys.stdin.buffer)
    except (ValueError, UnicodeError):
        event = None
    print(json.dumps(continuation(event)))


if __name__ == "__main__":
    main()
