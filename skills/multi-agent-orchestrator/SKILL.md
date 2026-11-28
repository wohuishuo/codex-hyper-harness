---
name: multi-agent-orchestrator
description: Fan out independent scouting, prototyping, and evaluation waves across tiered Codex profiles with disjoint outputs and token tracking.
---

# Multi-Agent Orchestrator

Run bounded parallel waves via `python harness/swarm_runner.py wave --spec wave.json --max-parallel 4`:
- `tier3-micro` (`gpt-5.6-luna`, low): extraction, scaffolding, URL parsing
- `tier3-scout` (`gpt-6-luna`, low): breadth search, candidate screening
- `tier2-builder` (`gpt-6.1-sol`, medium): code, tests, solver builds
- `tier1-architect` (`gpt-6.2-astra`, high): breakthrough algorithms, formal proofs, final audits
Every worker in a wave MUST write to a disjoint `--output` path.
