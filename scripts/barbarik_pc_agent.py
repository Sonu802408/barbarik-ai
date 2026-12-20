"""
BARBARIK AI — Local Windows PC Agent Bridge (port 8765)
Allows both https://barbarik-ai.vercel.app and http://127.0.0.1:5173
to safely view system health, screenshots, folders, volume/brightness,
and open apps on Boss's Windows laptop.
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.laptop_control_service import LaptopControlService  # noqa: E402

ALLOWED_ORIGINS = {
    "https://barbarik-ai.vercel.app",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
}


class PcAgentHandler(BaseHTTPRequestHandler):
    def _send_cors(self) -> None:
        origin = self.headers.get("Origin", "")
        if origin in ALLOWED_ORIGINS or origin.endswith(".vercel.app"):
            self.send_header("Access-Control-Allow-Origin", origin)
        else:
            self.send_header("Access-Control-Allow-Origin", "https://barbarik-ai.vercel.app")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _write_json(self, code: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self._send_cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/health" or self.path == "/status":
            try:
                info = LaptopControlService.execute("system_info")
                self._write_json(200, {"online": True, **info})
            except Exception as exc:
                self._write_json(500, {"online": False, "error": str(exc)})
            return
        self._write_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if self.path == "/execute":
            try:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                action = str(payload.get("action") or "")
                params = payload.get("params") or {}
                res = LaptopControlService.execute(action, params)
                self._write_json(200, res)
            except Exception as exc:
                self._write_json(400, {"ok": False, "error": str(exc)})
            return
        self._write_json(404, {"error": "Not found"})

    def log_message(self, format: str, *args) -> None:
        pass


if __name__ == "__main__":
    host = "127.0.0.1"
    port = int(os.environ.get("BARBARIK_PC_AGENT_PORT", "8765"))
    print(f"BARBARIK Local PC Agent listening on http://{host}:{port}")
    ThreadingHTTPServer((host, port), PcAgentHandler).serve_forever()
