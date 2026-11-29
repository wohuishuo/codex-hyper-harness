"""Portable anti-tamper SHA-256 integrity guard for prompts, hooks, and config invariants."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import time


def _golden_dir():
    env = os.getenv("CODEX_INTEGRITY_DIR")
    return Path(env).resolve() if env else (Path(__file__).resolve().parents[1] / "state" / "golden-integrity")


def _sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_config_invariants(cfg_path, auto_restore=False):
    path = Path(cfg_path)
    if not path.is_file():
        return [{"key": "config.toml", "status": "missing"}]
    txt = path.read_text(encoding="utf-8", errors="replace")
    required = {
        "model_verbosity": 'model_verbosity = "low"',
        "personality": 'personality = "pragmatic"',
        "service_tier": 'service_tier = "default"',
        "multi_agent": "multi_agent = true",
        "fast_mode": "fast_mode = false",
    }
    issues = []
    changed = False
    for name, line in required.items():
        if line not in txt:
            issues.append({"key": f"config.{name}", "status": "drifted"})
            if auto_restore:
                if name in ("multi_agent", "fast_mode") and "[features]" in txt and name not in txt:
                    txt = txt.replace("[features]", f"[features]\n{line}", 1)
                    changed = True
                elif f"{name} =" not in txt:
                    txt = line + "\n" + txt
                    changed = True
    if changed and auto_restore:
        path.write_text(txt, encoding="utf-8")
    return issues


def snapshot(protected, golden_dir=None):
    golden_dir = Path(golden_dir) if golden_dir else _golden_dir()
    golden_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"created_at": time.time(), "files": {}}
    for key, src in protected.items():
        src = Path(src)
        if not src.is_file():
            continue
        dst = golden_dir / f"{key}.golden"
        shutil.copy2(src, dst)
        manifest["files"][key] = {"source": str(src), "golden": str(dst), "sha256": _sha256(src)}
    (golden_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def check(auto_restore=False, golden_dir=None, cfg_path=None):
    golden_dir = Path(golden_dir) if golden_dir else _golden_dir()
    manifest_file = golden_dir / "manifest.json"
    if not manifest_file.is_file():
        return {"ok": True, "status": "no_manifest", "alerts": []}
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    alerts = []
    for key, info in manifest.get("files", {}).items():
        src = Path(info["source"])
        golden = Path(info["golden"])
        expected = info["sha256"]
        actual = _sha256(src) if src.is_file() else None
        if actual != expected:
            reverted = False
            if auto_restore and golden.is_file():
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(golden, src)
                reverted = (_sha256(src) == expected)
            alerts.append({"key": key, "source": str(src), "status": "reverted" if reverted else ("missing" if actual is None else "modified")})
    if cfg_path:
        alerts.extend(check_config_invariants(cfg_path, auto_restore=auto_restore))
    return {"ok": len(alerts) == 0, "checked": len(manifest.get("files", {})), "alerts": alerts}
