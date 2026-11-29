"""Zero-token Chromium/Edge browser extension diagnostics and non-destructive MV3 service-worker wake helper."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import time

DEFAULT_PLUGIN_SCRIPTS = Path.home() / ".codex" / "plugins" / "cache" / "openai-bundled" / "chrome" / "latest" / "scripts"


def _find_node():
    node = shutil.which("node")
    if node:
        return node
    raise FileNotFoundError("node executable not found on PATH")


def _run_js(script_name, *args, plugin_scripts=DEFAULT_PLUGIN_SCRIPTS, timeout_s=15):
    script = Path(plugin_scripts) / script_name
    if not script.is_file():
        return {"ok": False, "exit_code": -1, "data": None, "error": f"missing script: {script}"}
    try:
        proc = subprocess.run(
            [_find_node(), str(script), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except Exception as exc:
        return {"ok": False, "exit_code": -1, "data": None, "error": f"{type(exc).__name__}: {exc}"}
    raw = (proc.stdout or "").strip()
    data = None
    if raw:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"raw": raw}
    return {"ok": proc.returncode == 0, "exit_code": proc.returncode, "data": data, "error": (proc.stderr or "").strip() or None}


def diagnose(browser="edge", plugin_scripts=DEFAULT_PLUGIN_SCRIPTS):
    """Run read-only browser diagnostics for extension and native messaging host."""
    running = _run_js("chrome-is-running.js", "--browser", browser, "--json", plugin_scripts=plugin_scripts)
    extension = _run_js("check-extension-installed.js", "--browser", browser, "--json", plugin_scripts=plugin_scripts)
    native_host = _run_js("check-native-host-manifest.js", "--json", plugin_scripts=plugin_scripts)
    browser_running = bool((running.get("data") or {}).get("running"))
    ext_data = extension.get("data") or {}
    extension_enabled = bool(ext_data.get("installed") and ext_data.get("enabled") and extension.get("ok"))
    nh_data = native_host.get("data") or {}
    matching = [b for b in (nh_data.get("browsers") or []) if b.get("browserFamily") == browser]
    native_host_ok = bool(matching[0].get("correct")) if matching else bool(nh_data.get("correct"))
    return {
        "ok": browser_running and extension_enabled and native_host_ok,
        "woke": False,
        "browser": browser,
        "browser_running": browser_running,
        "extension_enabled": extension_enabled,
        "native_host_ok": native_host_ok,
        "diagnostics": {
            "chrome_is_running": running,
            "check_extension_installed": extension,
            "check_native_host_manifest": native_host,
        },
        "error": None if (browser_running and extension_enabled and native_host_ok) else "browser diagnostic check failed",
    }


def wake(browser="edge", wait_seconds=2.5, plugin_scripts=DEFAULT_PLUGIN_SCRIPTS):
    """Non-destructively open about:blank in an already-running browser profile to wake an idle MV3 extension."""
    diag = diagnose(browser=browser, plugin_scripts=plugin_scripts)
    if not diag["ok"]:
        return diag
    res = _run_js("open-chrome-window.js", "--browser", browser, "--json", plugin_scripts=plugin_scripts, timeout_s=20)
    if wait_seconds > 0 and res.get("ok"):
        time.sleep(wait_seconds)
    diag["diagnostics"]["open_chrome_window"] = res
    diag["woke"] = bool(res.get("ok"))
    diag["ok"] = bool(diag["ok"] and diag["woke"])
    return diag


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser", default="edge", choices=("edge", "chrome"))
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--wake", action="store_true")
    p.add_argument("--wait", type=float, default=2.5)
    args = p.parse_args()
    out = wake(browser=args.browser, wait_seconds=args.wait) if args.wake else diagnose(browser=args.browser)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    raise SystemExit(0 if out.get("ok") else 1)


if __name__ == "__main__":
    main()
