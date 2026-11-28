# Toxic Prompt Detox Guide

When Codex agents refuse to delegate, talk incessantly, or hallucinate work on irrelevant 2022 tasks, audit these four layers in order:

## 1. `<multi_agent_mode>` Suppression
Codex injects `<multi_agent_mode>Any earlier instruction enabling proactive multi-agent delegation no longer applies. Do not spawn sub-agents unless the user or applicable AGENTS.md/skill instructions explicitly ask...</multi_agent_mode>`.
- **Fix**: Delete any legacy "Do not use subagents" preference from `~/.codex/AGENTS.md`, enable `multi_agent = true` in `config.toml`, and state explicit multi-agent authorization in `AGENTS.md`.

## 2. Chatter & Essay Replies
- **Fix**: Set `model_verbosity = "low"` and `personality = "pragmatic"` in `config.toml` and every `.config.toml` profile, plus enforce a 3-line response contract (`DONE | NEXT | BLOCK`).

## 3. Stale-Lead Madness (2022–2024 Dead Listings)
Asking an LLM to "verify if source X can pay in 2 days" causes it to dutifully audit obsolete 2022 listings and write a solemn "0 earned" lecture.
- **Fix**: Enforce a **Hard 30-Day Freshness Filter** in `AGENTS.md` and monetization skills: discard stale/unfunded/AI-banned items silently in 0 seconds before opening any ticket.

## 4. Meta-Work Spirals
Workers given access to global hook/scheduler docs sometimes spend turns "testing hooks".
- **Fix**: Restrict hook/scheduler edits strictly to the Controller role and ban worker hook tests in every worker `AGENTS.md`.
