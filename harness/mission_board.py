"""Portable Plane-style Kanban & KPI SQLite backend for Codex Hyper-Harness."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import time

LANES = ("backlog", "ready", "in_progress", "waiting", "needs_human", "done", "dropped")
CATEGORIES = ("algorithm", "monetization", "competition", "infra", "browser")


def state_dir():
    env = os.getenv("CODEX_HARNESS_STATE_DIR")
    return Path(env).resolve() if env else (Path(__file__).resolve().parents[1] / "state")


def db_path():
    env = os.getenv("CODEX_MISSION_BOARD_DB")
    return Path(env).resolve() if env else (state_dir() / "mission_board.sqlite3")


def connect(path=None):
    target = Path(path) if path else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(target, timeout=15)
    db.row_factory = sqlite3.Row
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS tasks(
            id TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            lane TEXT NOT NULL,
            priority INTEGER DEFAULT 50,
            model_tier TEXT DEFAULT 'tier2-builder',
            action TEXT NOT NULL,
            acceptance TEXT NOT NULL,
            artifact_path TEXT,
            blocker_reason TEXT,
            score_metric TEXT,
            est_value TEXT,
            created_at REAL,
            updated_at REAL,
            started_at REAL,
            completed_at REAL,
            slacking_flags INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS agent_health(
            owner TEXT PRIMARY KEY,
            name TEXT,
            status TEXT,
            model_tier TEXT,
            active_task_id TEXT,
            last_artifact_at REAL,
            idle_since REAL,
            slacking_reason TEXT,
            updated_at REAL
        );
        CREATE TABLE IF NOT EXISTS token_ledger(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL,
            runner TEXT,
            owner TEXT,
            model_tier TEXT,
            model TEXT,
            task_id TEXT,
            input_tokens INTEGER,
            output_tokens INTEGER,
            cached_tokens INTEGER,
            duration_s REAL,
            status TEXT,
            artifact_path TEXT
        );
        CREATE TABLE IF NOT EXISTS hook_events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL,
            session_id TEXT,
            event_name TEXT,
            decision TEXT,
            ticket TEXT,
            reason TEXT
        );
        """
    )
    return db


def add_task(db, task_id, owner, title, category, lane, priority, model_tier, action, acceptance, est_value="", score_metric="", blocker_reason="", overwrite=False):
    if lane not in LANES:
        raise ValueError(f"invalid lane: {lane}")
    if category not in CATEGORIES:
        raise ValueError(f"invalid category: {category}")
    now = time.time()
    existing = db.execute("SELECT id FROM tasks WHERE id=?", (task_id,)).fetchone()
    if existing and not overwrite:
        return False
    with db:
        if existing:
            db.execute(
                """UPDATE tasks SET owner=?, title=?, category=?, lane=?, priority=?, model_tier=?,
                   action=?, acceptance=?, est_value=?, score_metric=?, blocker_reason=?, updated_at=? WHERE id=?""",
                (owner, title, category, lane, priority, model_tier, action, acceptance, est_value, score_metric, blocker_reason, now, task_id),
            )
        else:
            db.execute(
                """INSERT INTO tasks(id, owner, title, category, lane, priority, model_tier,
                   action, acceptance, blocker_reason, score_metric, est_value, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (task_id, owner, title, category, lane, priority, model_tier, action, acceptance, blocker_reason, score_metric, est_value, now, now),
            )
    return True


def next_task(db, owner=None):
    params = []
    where = "WHERE lane IN ('ready','backlog')"
    if owner:
        where += " AND owner=?"
        params.append(owner)
    row = db.execute(
        f"""SELECT * FROM tasks {where}
            ORDER BY CASE lane WHEN 'ready' THEN 0 ELSE 1 END, priority ASC, created_at ASC LIMIT 1""",
        params,
    ).fetchone()
    return dict(row) if row else None


def claim_task(db, task_id):
    now = time.time()
    with db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            raise ValueError(f"task not found: {task_id}")
        db.execute("UPDATE tasks SET lane='in_progress', started_at=coalesce(started_at,?), updated_at=? WHERE id=?", (now, now, task_id))
    return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())


def complete_task(db, task_id, artifact_path, score_metric=None):
    path = Path(artifact_path).resolve(strict=True)
    if not path.is_file() or path.stat().st_size < 20:
        raise ValueError(f"artifact must exist and be >= 20 bytes: {artifact_path}")
    now = time.time()
    with db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            raise ValueError(f"task not found: {task_id}")
        db.execute(
            """UPDATE tasks SET lane='done', artifact_path=?, score_metric=coalesce(?, score_metric),
               blocker_reason=NULL, completed_at=?, updated_at=? WHERE id=?""",
            (str(path), score_metric, now, now, task_id),
        )
    return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())


FORBIDDEN_BLOCK_PATTERNS = (
    "scope conflict", "exclusive responsibility", "special approval", "requires approval",
    "legal authorization", "agree to terms", "privacy policy", "check terms",
    "extension disconnected", "no edge found", "browser is not available", "browser-client", "timeout", "timed out", "eof",
    "compilation failed", "environment error",
    "特批", "独占职责", "职责范围", "范围冲突", "合法授权", "同意条款", "未发现可连接", "扩展未连接", "编译失败",
)
GENUINE_HUMAN_GATE_PATTERNS = (
    "login", "sign in", "sms", "otp", "qr", "kyc", "passport", "captcha", "turnstile",
    "cloudflare", "2fa", "mfa", "payment", "password",
    "登录", "验证码", "扫码", "人脸", "护照", "实名", "人机验证", "付款", "支付", "密码",
)


def block_human(db, task_id, reason, force=False):
    text = str(reason or "").strip()
    if not text:
        raise ValueError("human blocker reason required")
    lowered = text.lower()
    with db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            raise ValueError(f"task not found: {task_id}")
    if not force:
        matched_forbidden = [p for p in FORBIDDEN_BLOCK_PATTERNS if p in lowered]
        if matched_forbidden:
            with db:
                db.execute("UPDATE tasks SET slacking_flags=slacking_flags+1, updated_at=? WHERE id=?", (time.time(), task_id))
            raise ValueError(
                f"rejected bogus block-human ({', '.join(matched_forbidden)}): "
                "use 3-strike self-rescue or edge_wake instead of dumping on the human"
            )
        if not any(p in lowered for p in GENUINE_HUMAN_GATE_PATTERNS):
            with db:
                db.execute("UPDATE tasks SET slacking_flags=slacking_flags+1, updated_at=? WHERE id=?", (time.time(), task_id))
            raise ValueError(
                "rejected block-human: reason must name a genuine human-only gate "
                "(login/CAPTCHA/SMS/QR/KYC/payment)"
            )
    now = time.time()
    with db:
        db.execute("UPDATE tasks SET lane='needs_human', blocker_reason=?, updated_at=? WHERE id=?", (text, now, task_id))
    return dict(row), next_task(db, row["owner"])


def resolve_human(db, task_id, note=""):
    now = time.time()
    with db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            raise ValueError(f"task not found: {task_id}")
        action = row["action"] + (f" [Resolved: {note}]" if note else "")
        db.execute("UPDATE tasks SET lane='ready', blocker_reason=NULL, action=?, updated_at=? WHERE id=?", (action, now, task_id))
    return dict(db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone())


def move_task(db, task_id, lane, priority=None):
    if lane not in LANES:
        raise ValueError(f"invalid lane: {lane}")
    now = time.time()
    with db:
        db.execute("UPDATE tasks SET lane=?, priority=coalesce(?, priority), updated_at=? WHERE id=?", (lane, priority, now, task_id))
    row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise ValueError(f"task not found: {task_id}")
    return dict(row)


def log_token_usage(db, runner, owner, model_tier, model, task_id, input_tokens, output_tokens, cached_tokens, duration_s, status, artifact_path=""):
    with db:
        db.execute(
            """INSERT INTO token_ledger(ts, runner, owner, model_tier, model, task_id,
               input_tokens, output_tokens, cached_tokens, duration_s, status, artifact_path)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (time.time(), runner, owner, model_tier, model, task_id,
             int(input_tokens or 0), int(output_tokens or 0), int(cached_tokens or 0),
             round(float(duration_s or 0.0), 2), status, str(artifact_path or "")),
        )


def seed_backlog(db):
    seeds = [
        ("algo-baseline-bench", "algo-lead", "Establish Reproducible Local Evaluator & Baseline", "algorithm", "ready", 10, "tier1-architect",
         "Build standalone reference evaluator and record baseline metrics.", "Reproducible benchmark JSON on disk."),
        ("algo-multi-family-wave", "algo-lead", "Run 3-Family Hypothesis Wave via Swarm Runner", "algorithm", "backlog", 15, "tier3-scout",
         "Prototype 3 distinct algorithmic families on disjoint outputs.", "3 distinct candidate reports."),
        ("bounty-fresh-14d", "monetization-lead", "Source & Patch Live Funded Issues (<=14d Old)", "monetization", "ready", 15, "tier2-builder",
         "Filter out >30d stale leads; reproduce and pass tests on 1 active funded issue.", "Passing unit test log & patch diff."),
        ("browser-auth-step", "browser-lead", "Human Sign-In / 2FA Checkpoint", "browser", "needs_human", 50, "tier3-scout",
         "Complete interactive login/2FA in browser.", "Authenticated session verified.", "", "", "Requires human sign-in"),
    ]
    return sum(1 for row in seeds if add_task(db, *row))


def summary(db):
    tasks = [dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY priority ASC, created_at ASC")]
    by_lane = {lane: [] for lane in LANES}
    for t in tasks:
        by_lane.setdefault(t["lane"], []).append(t)
    fleet = [dict(r) for r in db.execute("SELECT * FROM agent_health ORDER BY owner")]
    tokens = [dict(r) for r in db.execute("SELECT model_tier, count(*) runs, sum(input_tokens) input_tokens, sum(output_tokens) output_tokens FROM token_ledger GROUP BY model_tier")]
    return {"counts": {k: len(v) for k, v in by_lane.items()}, "tasks": tasks, "by_lane": by_lane, "fleet": fleet, "tokens_by_tier": tokens}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("seed-backlog")
    sm = sub.add_parser("summary")
    sm.add_argument("--json", action="store_true")
    nx = sub.add_parser("next")
    nx.add_argument("--owner")
    args = p.parse_args()
    with closing(connect()) as db:
        if args.cmd == "init":
            print("initialized", db_path())
        elif args.cmd == "seed-backlog":
            print(json.dumps({"seeded": seed_backlog(db)}))
        elif args.cmd == "next":
            print(json.dumps(next_task(db, args.owner), ensure_ascii=False, indent=2))
        elif args.cmd == "summary":
            s = summary(db)
            print(json.dumps(s, ensure_ascii=False, indent=2) if args.json else s["counts"])


if __name__ == "__main__":
    main()
