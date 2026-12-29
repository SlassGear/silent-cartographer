"""Lightweight stdlib local HTTP API server (`silent-cartographer serve`) for external tooling & web hooks."""

from __future__ import annotations

import json
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .data_move import DataMoveError
from .service import StudioService
from .worker import dispatch


def run_http_server(service: StudioService, host: str = "127.0.0.1", port: int = 18660) -> None:
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            answer = {"/health": service.doctor, "/api/doctor": service.doctor, "/api/state": service.get_state}.get(self.path)
            if not answer:
                self._send_json(404, {"error": f"Unknown GET path {self.path}"})
                return
            try:
                with service.using_data():
                    result = answer()
            except DataMoveError as exc:
                self._send_json(503, {"error": str(exc)})
                return
            self._send_json(200, result)

        def do_POST(self) -> None:
            if self.path != "/api/rpc":
                self._send_json(404, {"error": "POST /api/rpc with {method, params}"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            try:
                # Requests run side by side; a move is refused during any of them and lets none in.
                with nullcontext() if body["method"] == "data.move" else service.using_data():
                    res = dispatch(service, body["method"], body.get("params") or {})
                self._send_json(200, {"ok": True, "result": res})
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})

        def log_message(self, format: str, *args: Any) -> None:
            pass

    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"The Silent Cartographer HTTP server listening on http://{host}:{port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
