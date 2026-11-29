"""Portable Excel-ready CSV & Markdown Reality Ledger generator."""
from contextlib import closing
import csv
from io import StringIO
import json
from pathlib import Path
import time

from mission_board import connect, summary


def generate_ledger(out_dir, db_path=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with closing(connect(db_path)) as db:
        sm = summary(db)
    rows = []
    for t in sm["tasks"]:
        rows.append({
            "id": t["id"],
            "owner": t["owner"],
            "title": t["title"],
            "lane": t["lane"],
            "model_tier": t["model_tier"],
            "score_metric": t.get("score_metric") or "",
            "artifact_path": t.get("artifact_path") or "",
            "blocker_reason": t.get("blocker_reason") or "",
        })
    fields = ["id", "owner", "title", "lane", "model_tier", "score_metric", "artifact_path", "blocker_reason"]
    buf = StringIO()
    w = csv.DictWriter(buf, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)
    csv_path = out_dir / "reality_ledger.csv"
    csv_path.write_text(buf.getvalue(), encoding="utf-8-sig")
    md_lines = [f"# Reality Ledger ({time.strftime('%Y-%m-%d %H:%M:%S')})", "", "| " + " | ".join(fields) + " |", "|" + "|".join(["---"] * len(fields)) + "|"]
    for r in rows:
        md_lines.append("| " + " | ".join(str(r[k]).replace("|", "/") for k in fields) + " |")
    md_path = out_dir / "reality_ledger.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return {"rows": len(rows), "csv_path": str(csv_path), "md_path": str(md_path)}
