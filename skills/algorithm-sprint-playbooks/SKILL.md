---
name: algorithm-sprint-playbooks
description: High-velocity execution playbook for algorithm and ML competitions.
---

# Algorithm Sprint Playbooks

1. Build an exact local evaluator and baseline first.
2. Fan out >=3 distinct algorithmic families via `swarm_runner.py`.
3. Queue heavy compiles/benchmarks with `priority_build_queue.py add --priority 15`.
4. Promote only candidates beating baseline on held-out metrics; verify AI rules before coding.
