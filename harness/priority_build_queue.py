"""Portable priority FIFO build queue with anti-head-of-line blocking."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time


def store_dir():
    env = os.getenv("CODEX_BUILD_STORE")
    return Path(env).resolve() if env else (Path(__file__).resolve().parents[1] / "state/builds")


def connect():
    d = store_dir()
    d.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(d / "queue.sqlite3", timeout=15)
    db.row_factory = sqlite3.Row
    db.executescript(
        """CREATE TABLE IF NOT EXISTS jobs(
             id INTEGER PRIMARY KEY, cwd TEXT, argv TEXT, timeout INTEGER,
             state TEXT, created REAL, started REAL, finished REAL, rc INTEGER,
             detail TEXT, priority INTEGER DEFAULT 50, next_try_at REAL DEFAULT 0);"""
    )
    return db


def add_job(cwd, argv, priority=50, timeout=600):
    with closing(connect()) as db, db:
        jid = db.execute(
            "INSERT INTO jobs(cwd,argv,timeout,state,created,priority,next_try_at) VALUES(?,?,?,'queued',?,?,0)",
            (str(Path(cwd).resolve()), json.dumps(argv), timeout, time.time(), priority),
        ).lastrowid
    return jid


def next_eligible_job(db, now=None):
    now = now or time.time()
    return db.execute(
        "SELECT * FROM jobs WHERE state='queued' AND coalesce(next_try_at,0)<=? ORDER BY priority ASC, id ASC LIMIT 1",
        (now,),
    ).fetchone()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--cwd", default=".")
    a.add_argument("--priority", type=int, default=50)
    a.add_argument("argv", nargs=argparse.REMAINDER)
    sub.add_parser("status")
    args = p.parse_args()
    if args.cmd == "add":
        argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        print(json.dumps({"job": add_job(args.cwd, argv, args.priority)}))
    else:
        with closing(connect()) as db:
            print(json.dumps([dict(r) for r in db.execute("SELECT id,state,priority,rc FROM jobs ORDER BY priority ASC, id ASC")]))


if __name__ == "__main__":
    main()
