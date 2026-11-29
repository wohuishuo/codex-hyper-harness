# Codex Hyper-Harness v2

**A zero-waste, tiered multi-agent orchestration harness, anti-slacking watchdog, priority build queue, and Plane-style Mission Board for OpenAI Codex.**

---

## Why Codex Stalls, Talks Too Much, and Hallucinates Stale Tasks

When running 10+ autonomous Codex threads in parallel across competitions, engineering builds, and browser automation, default Codex setups suffer from 6 systematic failure modes:

1. **Injected `<multi_agent_mode>` Suppression**: Runtime prompts often prepend *"Do not spawn sub-agents unless AGENTS.md explicitly asks..."*. Any stale preference line in global `AGENTS.md` silently disables all delegation.
2. **Verbosity & "0-Result Lecture" Syndrome**: Without `model_verbosity = "low"`, `personality = "pragmatic"`, and a strict 3-line Silent Execution output contract, agents burn tokens writing multi-paragraph progress essays and lecturing the user when a task yields zero immediate payout.
3. **Stale-Lead Trap (e.g., 2022–2024 Dead Listings)**: Without a hard freshness gate (discarding >30-day expired listings silently in 0 seconds), top-tier models waste high-reasoning turns verifying ancient $0 bounties or closed applications.
4. **Meta-Work Spirals**: Workers left without strict scope isolation start inspecting or "testing" their own `Stop` hooks instead of writing deliverables.
5. **Single-Core / CPU-Threshold Build Deadlocks**: Naive resource gates (e.g. requiring overall CPU < 80% & 4 GiB RAM) cause FIFO build queues to head-of-line block indefinitely even when multi-core CPUs have idle cores.
6. **Passive Waiting**: Threads wait idly for builds, external judges, or human logins instead of parking human-only steps into a `needs_human` lane and pulling the next independent task.

---

## Architecture

```mermaid
flowchart TB
    User["Human Operator (Zero-Interaction Default)"] -->|Reviews only needs_human| Board["Mission Board UI (127.0.0.1:8765)"]
    Board <--> DB[(mission_board.sqlite3)]
    Sup["Tier 0 Supervisor (Zero-Token Python Loop)"] -->|Syncs & Auto-Refills| DB
    Sup -->|Flags Slacking / Kicks Builds| BQ["Priority Build Queue (Anti-HOL + Core Affinity)"]
    Sup -->|Triggers Cheap Fan-Out| Swarm["Swarm Runner (codex exec -p tier*)"]
    Swarm --> T3M["Tier 3 Micro (gpt-5.6-luna / low)"]
    Swarm --> T3S["Tier 3 Scout (gpt-6-luna / low)"]
    Swarm --> T2B["Tier 2 Builder (gpt-6.1-sol / med)"]
    Swarm --> T1A["Tier 1 Architect (gpt-6.2-astra / high)"]
    T1A & T2B & T3S -->|Heavy Compiles & Evals| BQ
    Hook["Stop / SubagentStop Anti-Slacking Guard"] -->|Blocks empty prose stops (max 2 nudges)| T1A & T2B
```

## 4-Tier Model Routing

| Tier | Profile | Model + Reasoning | Verbosity / Personality | Workload |
|---|---|---|---|---|
| **Tier 0** | Python Scripts | Deterministic (0 LLM tokens) | — | Queueing, state sync, slacking audit, HTTP board, log parsing |
| **Tier 3 Micro** | `tier3-micro` | `gpt-5.6-luna` (`low`) | `low` / `pragmatic` | URL/JSON extraction, scaffolding, mechanical edits |
| **Tier 3 Scout** | `tier3-scout` | `gpt-6-luna` (`low`) | `low` / `pragmatic` | Breadth search, multi-candidate screening, lightweight audits |
| **Tier 2 Builder** | `tier2-builder` | `gpt-6.1-sol` (`medium`) | `low` / `pragmatic` | Solvers, bug fixes, tests, deliverable packaging |
| **Tier 1 Architect** | `tier1-architect` | `gpt-6.2-astra` (`high`) | `low` / `pragmatic` | Breakthrough algorithms, formal proofs, final independent audits |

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

# 6. Use the unified multi-domain CLI cockpit (switch between competition / research / monetization)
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
- `domains/monetization.json`: Fresh `<=14d` funded open-source bounties & deliverables.

- **Tier 0 Supervisor (`harness/supervisor.py`)**: Zero-token loop detecting slacking, auto-refilling idle workers, and protecting quota.
- **Anti-Tamper Integrity Guard (`harness/integrity_guard.py`)**: SHA-256 verification and automatic restoration for `AGENTS.md`, stop hooks, and `service_tier=default` / `fast_mode=false` config invariants.
- **Reality Ledger (`harness/reality_ledger.py`)**: Generates Excel-compatible UTF-8-BOM CSV and Markdown tables separating real code/package artifacts from prose memos.
- **One-Shot Submission Gate (`harness/submission_gate.py`)**: Requires independent `tier1-architect` PASS audit (`readiness_score >= 85`) before consuming one-shot submissions, and positive local delta on multi-submit contests.
- **Hybrid Parallel Pool (`harness/swarm_pool.py`)**: Hardware-aware dynamic concurrency scaling across desktop threads + headless swarm workers.

## Documentation

- [Architecture Deep Dive](docs/ARCHITECTURE.md)
- [Toxic Prompt Detox Guide](docs/TOXIC_PROMPT_DETOX.md)
- [MIT License](LICENSE)
