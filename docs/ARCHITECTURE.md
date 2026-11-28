# Architecture Deep Dive

## 1. Control Plane vs. Data Plane

Codex Hyper-Harness separates **deterministic coordination (Tier 0 Python + SQLite)** from **LLM reasoning (Tiers 1–3)**:

- **Canonical State (`mission_board.sqlite3`)**: Stores Kanban tasks (`backlog`, `ready`, `in_progress`, `waiting`, `needs_human`, `done`, `dropped`), per-agent health (`agent_health`), token telemetry (`token_ledger`), and bounded hook decisions (`hook_events`).
- **Zero-Token Supervisor (`supervisor.py`)**: Polls state every 30s without calling any LLM. Detects slacking (premature `complete` with empty/bureaucratic artifacts, stalled `in_progress` tasks, missing handoffs), auto-refills idle workers from `ready`/`backlog`, and restarts lost build workers.
- **Exception-Only Auditor**: The recurring LLM heartbeat runs the Tier 0 pulse first and immediately exits with `<decision>SILENT</decision>` unless `ESCALATION_NEEDED: true`.

## 2. Priority Build Queue & Anti-Head-of-Line Blocking

`priority_build_queue.py` + `local_check.py`:
- Jobs carry an integer `priority` (lower runs first) and `next_try_at` cooldown timestamp.
- If a job hits resource limits (`exit 75` before starting), `next_try_at` defers it by 15s so smaller, higher-priority jobs behind it execute immediately.
- `local_check.py` inspects per-core idle fractions (not just global average CPU) and binds each heavy build to the idlest CPU core with a memory limit.

## 3. Bounded Anti-Slacking Stop Hook

`stop_guard_hook.py` supports two safe continuation mechanisms:
1. **Explicit Handoff (`[CODEX_NEXT] <action>`)**: Deduplicated via SHA-256 in SQLite so identical markers never loop.
2. **Active-Ticket Guard**: For managed worker threads only, if a worker stops with an unfinished `in_progress` ticket and no recent checkpoint, the hook blocks stop at most `max_nudges=2` times and fails open `{}` on any IO/DB error or `stop_hook_active=True`.
