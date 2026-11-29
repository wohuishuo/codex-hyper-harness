# Codex Hyper-Harness v2

[English](README.md) · [简体中文](README.zh-CN.md)

**A deterministic, tiered multi-agent orchestration framework featuring a zero-token supervisor, execution-integrity watchdog, priority build queue, and SQLite Mission Board.**

---

## Key Orchestration Failure Modes Addressed

When running 10+ autonomous coding threads in parallel across algorithmic contests, engineering builds, and verification workflows, naive agent setups frequently suffer from six failure modes:

1. **Silent Subagent Suppression**: Conflicting prompt rules in stale configuration files silently disable parallel delegation.
2. **Verbose Zero-Output Loops**: Without concise structured reporting contracts (`low` verbosity, deterministic progress schemas), agents consume tokens writing prose status essays instead of producing verified diffs.
3. **Stale-Lead Waste**: Without strict freshness filtering (pruning >30-day expired tasks automatically in 0 seconds), top-tier models waste high-reasoning turns inspecting closed issues.
4. **Meta-Work Spirals**: Unscoped workers drift into testing harness hooks rather than shipping deliverables.
5. **Head-of-Line Build Deadlocks**: Coarse CPU/RAM thresholds stall multi-core build queues indefinitely.
6. **Blocking Human Waits**: Threads idle on human-only steps instead of parking them into a `needs_human` queue and pulling the next independent task.

---

## Architecture

```mermaid
flowchart TB
    User["Human Operator (Zero-Interaction Default)"] -->|Reviews only needs_human| Board["Mission Board UI (127.0.0.1:8765)"]
    Board <--> DB[(mission_board.sqlite3)]
    Sup["Tier 0 Supervisor (Zero-Token Python Loop)"] -->|Syncs & Auto-Refills| DB
    Sup -->|Detects Idle/Stall & Kicks Builds| BQ["Priority Build Queue (Anti-HOL + Core Affinity)"]
    Sup -->|Triggers Cheap Fan-Out| Swarm["Swarm Runner (codex exec -p tier*)"]
    Swarm --> T3M["Tier 3 Micro (Lightweight / low reasoning)"]
    Swarm --> T3S["Tier 3 Scout (Fast Explorer / low reasoning)"]
    Swarm --> T2B["Tier 2 Builder (Balanced Coder / med reasoning)"]
    Swarm --> T1A["Tier 1 Architect (Deep Reasoner / high reasoning)"]
    T1A & T2B & T3S -->|Heavy Compiles & Evals| BQ
    Hook["Stop / SubagentStop Execution-Integrity Guard"] -->|Blocks empty prose stops (max 2 nudges)| T1A & T2B
```

## 4-Tier Model Routing

| Tier | Profile | Reasoning Tier | Verbosity / Style | Workload |
|---|---|---|---|---|
| **Tier 0** | Python Scripts | Deterministic (0 LLM tokens) | — | Queueing, state sync, stall audit, HTTP board, log parsing |
| **Tier 3 Micro** | `tier3-micro` | Fast Micro (`low`) | `low` / `pragmatic` | URL/JSON extraction, scaffolding, mechanical edits |
| **Tier 3 Scout** | `tier3-scout` | Lightweight Scout (`low`) | `low` / `pragmatic` | Breadth search, multi-candidate screening, lightweight audits |
| **Tier 2 Builder** | `tier2-builder` | Balanced Coder (`medium`) | `low` / `pragmatic` | Solvers, bug fixes, tests, deliverable packaging |
| **Tier 1 Architect** | `tier1-architect` | Deep Architect (`high`) | `low` / `pragmatic` | Breakthrough algorithms, formal proofs, final independent audits |

## Quickstart

```bash
# 1. Copy tiered profiles to ~/.codex/
cp profiles/*.config.toml ~/.codex/

# 2. Initialize & seed the Mission Board
python harness/mission_board.py seed-backlog

# 3. Run the Plane-style Mission Board (127.0.0.1:8765)
python harness/board_server.py --port 8765

# 4. Run a zero-token supervision pulse
python harness/supervisor.py pulse --auto-refill --kick-builds

# 5. Run a tiered subagent wave (dry-run or live)
python harness/swarm_runner.py dry-run --spec examples/wave.example.json

# 6. Use the unified multi-domain CLI cockpit
python harness/hyperctl.py status
python harness/hyperctl.py domain list
python harness/hyperctl.py domain seed research   # Switch & seed autonomous scientific research mode
python harness/hyperctl.py shell                  # Interactive terminal cockpit

# 7. Run tests
python -m unittest discover -s tests -v
```

## Multi-Domain Modes (`domains/`)

Codex Hyper-Harness is domain-agnostic. Switch roles, KPIs, and starter pipelines without rewriting the orchestrator:
- `domains/competition.json`: Multi-contest sprint (solvers, benchmarks, submissions).
- `domains/research.json`: Autonomous scientific & algorithm research (Principal Investigator, Literature Scout, Hypothesis Generator, Experiment Builder, Formal Reviewer).
- `domains/monetization.json`: Open-source issue triage & bounded deliverable sprints.

- **Tier 0 Supervisor (`harness/supervisor.py`)**: Deterministic zero-token loop detecting stalled threads, auto-refilling idle workers, and protecting quota.
- **Anti-Tamper Integrity Guard (`harness/integrity_guard.py`)**: SHA-256 verification and automatic restoration for `AGENTS.md`, stop hooks, and `service_tier=default` / `fast_mode=false` config invariants.
- **Reality Ledger (`harness/reality_ledger.py`)**: Generates Excel-compatible UTF-8-BOM CSV and Markdown tables separating real code/package artifacts from prose memos.
- **One-Shot Submission Gate (`harness/submission_gate.py`)**: Requires independent `tier1-architect` PASS audit (`readiness_score >= 85`) before consuming one-shot submissions, and positive local delta on multi-submit contests.
- **Hybrid Parallel Pool (`harness/swarm_pool.py`)**: Hardware-aware dynamic concurrency scaling across desktop threads + headless swarm workers.

## Documentation

- [Architecture Deep Dive](docs/ARCHITECTURE.md)
- [Toxic Prompt Detox Guide](docs/TOXIC_PROMPT_DETOX.md)
- [MIT License](LICENSE)
