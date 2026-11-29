from contextlib import closing
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HARNESS_DIR = Path(__file__).resolve().parents[1] / "harness"
sys.path.insert(0, str(HARNESS_DIR))

import edge_wake as ew
import hyperctl as hc
import integrity_guard as ig
import mission_board as mb
import priority_build_queue as pbq
import reality_ledger as rl
import stop_guard_hook as hook
import submission_gate as sg
import supervisor as sup
import swarm_pool as sp
import swarm_runner as sr


class SanitizedHarnessTests(unittest.TestCase):
    def test_mission_board_lifecycle_and_artifact_gate(self):
        with TemporaryDirectory() as td:
            db_file = Path(td) / "board.sqlite3"
            with closing(mb.connect(db_file)) as db:
                mb.add_task(db, "t1", "w1", "Build solver", "algorithm", "ready", 10, "tier2-builder", "code", "artifact")
                mb.add_task(db, "t2", "w1", "Backup task", "algorithm", "backlog", 20, "tier3-scout", "code", "artifact")
                self.assertEqual(mb.next_task(db, "w1")["id"], "t1")
                for bogus in ("scope conflict requires special approval", "extension disconnected", "agree to terms"):
                    with self.assertRaises(ValueError):
                        mb.block_human(db, "t1", bogus)
                blocked, nxt = mb.block_human(db, "t1", "needs login")
                self.assertEqual(blocked["id"], "t1")
                self.assertEqual(nxt["id"], "t2")
                small = Path(td) / "tiny.txt"
                small.write_text("hi")
                with self.assertRaises(ValueError):
                    mb.complete_task(db, "t2", small)
                real = Path(td) / "solver.py"
                real.write_text("print('verified benchmark score = 0.99')\n")
                done = mb.complete_task(db, "t2", real, "score=0.99")
                self.assertEqual(done["lane"], "done")

    def test_stop_hook_dedup_and_bounded_nudge(self):
        with TemporaryDirectory() as td:
            os.environ["CODEX_HOOK_STATE_DB"] = str(Path(td) / "hook.sqlite3")
            os.environ["CODEX_MISSION_BOARD_DB"] = str(Path(td) / "board.sqlite3")
            with closing(mb.connect()) as db:
                mb.add_task(db, "t-run", "sess-1", "Run bench", "algorithm", "in_progress", 10, "tier2-builder", "run", "out")
                db.execute("UPDATE tasks SET updated_at = 1 WHERE id='t-run'")
                db.commit()
            res1 = hook.continuation({"hook_event_name": "Stop", "session_id": "sess-1", "last_assistant_message": "idle"})
            self.assertEqual(res1.get("decision"), "block")
            res2 = hook.continuation({"hook_event_name": "Stop", "session_id": "sess-1", "last_assistant_message": "idle"})
            self.assertEqual(res2.get("decision"), "block")
            res3 = hook.continuation({"hook_event_name": "Stop", "session_id": "sess-1", "last_assistant_message": "idle"})
            self.assertEqual(res3, {})

    def test_swarm_dry_run_and_priority_queue(self):
        with TemporaryDirectory() as td:
            os.environ["CODEX_BUILD_STORE"] = str(Path(td) / "builds")
            j1 = pbq.add_job(td, ["python", "low.py"], priority=50)
            j2 = pbq.add_job(td, ["python", "high.py"], priority=10)
            with closing(pbq.connect()) as db:
                nxt = pbq.next_eligible_job(db)
                self.assertEqual(nxt["id"], j2)
            spec = Path(td) / "wave.json"
            spec.write_text(json.dumps({
                "tasks": [
                    {"id": "a", "tier": "tier3-micro", "output": str(Path(td) / "a.md"), "prompt": "do a"},
                    {"id": "b", "tier": "tier2-builder", "output": str(Path(td) / "b.md"), "prompt": "do b"},
                ]
            }))
            out = sr.run_wave(spec, dry_run=True)
            self.assertEqual(out["done"], 2)

    def test_supervisor_pulse(self):
        with TemporaryDirectory() as td:
            db_file = Path(td) / "sup.sqlite3"
            with closing(mb.connect(db_file)) as db:
                mb.seed_backlog(db)
            res = sup.pulse(db_file)
            self.assertFalse(res["ESCALATION_NEEDED"])

    def test_hyperctl_domain_switching_and_seeding(self):
        with TemporaryDirectory() as td:
            old_state = os.environ.get("CODEX_HARNESS_STATE_DIR")
            old_db = os.environ.get("CODEX_MISSION_BOARD_DB")
            os.environ["CODEX_HARNESS_STATE_DIR"] = td
            os.environ["CODEX_MISSION_BOARD_DB"] = str(Path(td) / "board.sqlite3")
            try:
                domains = hc.list_domains()
                self.assertGreaterEqual(len(domains), 3)
                cfg, seeded = hc.use_domain("research", seed=True)
                self.assertEqual(cfg["name"], "research")
                self.assertGreaterEqual(seeded, 2)
                self.assertEqual(hc.get_active_domain()["name"], "research")
            finally:
                if old_state is None:
                    os.environ.pop("CODEX_HARNESS_STATE_DIR", None)
                else:
                    os.environ["CODEX_HARNESS_STATE_DIR"] = old_state
                if old_db is None:
                    os.environ.pop("CODEX_MISSION_BOARD_DB", None)
                else:
                    os.environ["CODEX_MISSION_BOARD_DB"] = old_db

    def test_integrity_gate_ledger_and_pool(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "AGENTS.md"
            f1.write_text("# clean\n", encoding="utf-8")
            cfg = root / "config.toml"
            cfg.write_text('model_verbosity = "low"\npersonality = "pragmatic"\nservice_tier = "default"\n[features]\nmulti_agent = true\nfast_mode = false\n', encoding="utf-8")
            gdir = root / "golden"
            ig.snapshot({"a": f1}, golden_dir=gdir)
            f1.write_text("# tampered\n", encoding="utf-8")
            res = ig.check(auto_restore=True, golden_dir=gdir, cfg_path=cfg)
            self.assertFalse(res["ok"])
            self.assertEqual(f1.read_text(encoding="utf-8"), "# clean\n")

            audit = root / "audit.json"
            self.assertFalse(sg.evaluate_request({"action": "submit", "submission_policy": "one_shot"}, audit)["allowed"])
            audit.write_text(json.dumps({"tests_passed": True, "verdict": "PASS", "reviewer_tier": "tier1-architect", "readiness_score": 90}))
            self.assertTrue(sg.evaluate_request({"action": "submit", "submission_policy": "one_shot"}, audit)["allowed"])

            db_file = root / "ledger.sqlite3"
                with closing(mb.connect(db_file)) as db:
                    mb.seed_backlog(db)
                    forced, _ = mb.block_human(db, "algo-baseline-bench", "manual gate override", force=True)
                    self.assertEqual(forced["id"], "algo-baseline-bench")
            led = rl.generate_ledger(root / "out", db_file)
            self.assertGreaterEqual(led["rows"], 4)
            self.assertEqual(sp.recommended_headless_slots(8.0, 40.0, 20, 14), 6)
            diag = ew.diagnose(plugin_scripts=root / "missing")
            for k in ("ok", "woke", "browser_running", "extension_enabled", "native_host_ok", "diagnostics", "error"):
                self.assertIn(k, diag)


if __name__ == "__main__":
    unittest.main()
