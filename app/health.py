import json
import logging
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import Settings, load_settings
from .db import Database

log = logging.getLogger(__name__)


def _make_handler(db: Database, started_at: str):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (required name)
            if self.path.rstrip("/") not in ("", "/health"):
                self.send_response(404)
                self.end_headers()
                return
            try:
                body = {"status": "ok", "started_at": started_at, "stats": db.stats()}
                code = 200
            except Exception as exc:
                body = {"status": "error", "error": str(exc)}
                code = 503
            payload = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            return

    return Handler


def start_health_server(settings: Settings, db: Database, started_at: str) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("0.0.0.0", settings.health_port), _make_handler(db, started_at))
    thread = threading.Thread(target=server.serve_forever, name="health", daemon=True)
    thread.start()
    log.info("Health server listening on :%d", settings.health_port)
    return server


def _check() -> int:
    settings = load_settings()
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{settings.health_port}/health", timeout=5
        ) as resp:
            return 0 if resp.status == 200 else 1
    except Exception:
        return 1


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(_check())
