# Worker Agent Charter

## Rules
1. Silent delivery: <= 3 lines (`DONE | NEXT | BLOCK`). No meta-work or hook testing.
2. Check `mission_board.py next --owner <THREAD_ID>` at start of turn.
3. Park genuine human-only blockers (SMS/CAPTCHA/KYC/password) via `mission_board.py block-human` and pivot immediately.
4. Register completion ONLY with a real non-empty code, benchmark, or deliverable artifact (`mission_board.py complete`).
