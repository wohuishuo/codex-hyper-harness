"""Portable quality gate protecting one-shot contests and preventing regressions on multi-submit contests."""
import json
from pathlib import Path


def is_final_submission_request(req):
    if req.get("read_only") is True:
        return False
    markers = " ".join(str(req.get(k, "")) for k in ("action", "kind", "task", "operation", "mode", "intent")).casefold()
    if any(w in markers for w in ("read_only", "readonly", "check", "status", "judge", "reconcile", "login", "signup", "register")):
        if "submit" not in markers and "upload_entry" not in markers:
            return False
    return any(w in markers for w in ("submit", "final_entry", "upload_submission", "deliver_final")) or bool(req.get("is_final_submission"))


def evaluate_request(req, audit_path=None):
    if not is_final_submission_request(req):
        return {"allowed": True, "reason": "non_final_action"}
    policy = req.get("submission_policy", "multi_submit")
    if policy == "one_shot":
        p = Path(audit_path) if audit_path else (Path(req["pre_submit_audit_path"]) if req.get("pre_submit_audit_path") else None)
        if not p or not p.is_file():
            return {"allowed": False, "policy": "one_shot", "reason": "blocked_quality_gate_one_shot"}
        audit = json.loads(p.read_text(encoding="utf-8-sig"))
        ok = (
            audit.get("tests_passed") is True
            and str(audit.get("verdict", "")).upper() == "PASS"
            and str(audit.get("reviewer_tier", "")) == "tier1-architect"
            and float(audit.get("readiness_score", 0)) >= 85
        )
        return {"allowed": ok, "policy": "one_shot", "reason": "one_shot_audit_passed" if ok else "blocked_quality_gate_one_shot"}
    if req.get("is_first_baseline") is True or req.get("local_delta_positive") is True:
        return {"allowed": True, "policy": "multi_submit", "reason": "multi_submit_improvement_verified"}
    return {"allowed": False, "policy": "multi_submit", "reason": "blocked_quality_gate_no_improvement"}
