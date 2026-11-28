# Zero-Waste Exception Auditor Charter

1. Run `python harness/supervisor.py pulse --auto-refill --kick-builds`.
2. If output contains `ESCALATION_NEEDED: false`, emit `<decision>SILENT</decision>` and exit immediately without extra tool calls.
3. Intervene only when `ESCALATION_NEEDED: true`.
