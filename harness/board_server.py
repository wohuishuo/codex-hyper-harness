"""Portable lightweight Plane-style HTTP Mission Board server (127.0.0.1 only)."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import time
from urllib.parse import unquote, urlparse

import mission_board
import supervisor

START_TIME = time.time()


def create_handler():
    ui_path = Path(__file__).with_name("board_ui.html")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send_json(self, code, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == "/":
                html = ui_path.read_bytes() if ui_path.is_file() else b"<h1>Mission Board</h1>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
            elif parsed.path == "/api/health":
                self._send_json(200, {"ok": True, "pid": os.getpid(), "uptime_s": round(time.time() - START_TIME, 1)})
            elif parsed.path == "/api/state":
                with closing(mission_board.connect()) as db:
                    self._send_json(200, {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "board": mission_board.summary(db)})
            else:
                self._send_json(404, {"error": "not_found"})

        def do_POST(self):
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0") or "0")
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
            if parsed.path == "/api/tasks":
                tid = body.get("id") or f"task-{int(time.time())}"
                with closing(mission_board.connect()) as db:
                    added = mission_board.add_task(
                        db, tid, body.get("owner", "worker-1"), body["title"], body.get("category", "algorithm"),
                        body.get("lane", "ready"), int(body.get("priority", 25)), body.get("model_tier", "tier2-builder"),
                        body.get("action", body["title"]), body.get("acceptance", "Verified artifact"), overwrite=True,
                    )
                self._send_json(200, {"ok": True, "id": tid, "added": added})
            elif parsed.path.startswith("/api/tasks/") and parsed.path.endswith("/move"):
                tid = unquote(parsed.path.split("/")[3])
                with closing(mission_board.connect()) as db:
                    updated = mission_board.move_task(db, tid, body.get("lane", "ready"), body.get("priority"))
                self._send_json(200, {"ok": True, "task": updated})
            elif parsed.path == "/api/supervisor/pulse":
                self._send_json(200, supervisor.pulse())
            else:
                self._send_json(404, {"error": "not_found"})

    return Handler


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=int(os.getenv("CODEX_BOARD_PORT", "8765")))
    args = p.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), create_handler())
    print(f"Mission Board listening on http://127.0.0.1:{args.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
