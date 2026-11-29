"""Portable dynamic hybrid parallel pool controller."""
import json
from pathlib import Path
import time


def recommended_headless_slots(mem_gib, cpu_pct, target_total=20, desktop_count=14, calibrated_max=None):
    desired = max(0, int(target_total) - int(desktop_count))
    if calibrated_max is not None:
        desired = min(desired, int(calibrated_max))
    if mem_gib < 2.0 or cpu_pct >= 90.0:
        return 0
    if mem_gib < 4.0 or cpu_pct >= 78.0:
        return min(2, desired)
    if mem_gib < 6.0 or cpu_pct >= 65.0:
        return min(4, desired)
    return max(min(desired, 16), 6 if target_total >= 20 else desired)


def update_scale(pool_path, target_total=20, desktop_threads=14, calibrated_safe_max=None, mem_gib=8.0, cpu_pct=40.0):
    slots = recommended_headless_slots(mem_gib, cpu_pct, target_total, desktop_threads, calibrated_safe_max)
    data = {
        "target_parallel": int(target_total),
        "desktop_threads": int(desktop_threads),
        "calibrated_safe_max": calibrated_safe_max,
        "recommended_headless": slots,
        "effective_total_capacity": int(desktop_threads) + slots,
        "updated_at": time.time(),
    }
    p = Path(pool_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data
