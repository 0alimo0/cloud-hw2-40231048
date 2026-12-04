"""HTTP API for the lab queue.

Bodies are plain text, not JSON:
  GET  /health                  200  ok
  POST /join   {"name": "..."}  200  ticket number, or 400 if the name is rejected
  POST /next                    200  name, or 404 empty

Listen on PORT (default 8000). The queue file is DATA_DIR/queue.txt
(DATA_DIR defaults to /data). main() must bind 0.0.0.0 so the published
port is reachable. serve() must use the host it is given.
"""

import json
import os
from collections.abc import Callable
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter
from typing import Protocol

from .queue import join, take


class QueueHTTPServer(ThreadingHTTPServer):
    request_queue_size = 256


class QueueUnavailable(RuntimeError):
    """The queue backend could not serve the request."""


class QueueBackend(Protocol):
    def join(self, name: str) -> int: ...
    def take(self) -> str: ...


def serve(
    host: str,
    port: int,
    data_dir: str,
    *,
    backend: QueueBackend | None = None,
    observe: Callable[[str, str, int, float], None] | None = None,
    render_metrics: Callable[[], tuple[bytes, str]] | None = None,
) -> None:
    """Listen until the process is stopped."""
    queue_path = Path(data_dir) / "queue.txt"
    join_name = backend.join if backend is not None else partial(join, queue_path)
    take_name = backend.take if backend is not None else partial(take, queue_path)

    class Handler(BaseHTTPRequestHandler):
        def respond(
            self, status: int, body: bytes, content_type: str = "text/plain; charset=utf-8"
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/metrics" and render_metrics is not None:
                body, content_type = render_metrics()
                self.respond(200, body, content_type)
                return
            self.dispatch()

        def do_POST(self) -> None:
            self.dispatch()

        def dispatch(self) -> None:
            started = perf_counter()
            try:
                status, text = self.route()
            except QueueUnavailable:
                status, text = 503, "queue unavailable"
            if observe is not None:
                route = self.path if self.path in {"/health", "/join", "/next"} else "other"
                observe(self.command, route, status, perf_counter() - started)
            self.respond(status, text.encode("utf-8"))

        def route(self) -> tuple[int, str]:
            if self.command == "GET" and self.path == "/health":
                return 200, "ok"
            if self.command == "POST" and self.path == "/join":
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if size <= 0:
                        raise ValueError("missing body")
                    payload = json.loads(self.rfile.read(size).decode("utf-8"))
                    if not isinstance(payload, dict) or "name" not in payload:
                        raise ValueError("missing name")
                    ticket = join_name(payload["name"])
                except ValueError:
                    return 400, "invalid name"
                return 200, str(ticket)
            if self.command == "POST" and self.path == "/next":
                try:
                    return 200, take_name()
                except LookupError:
                    return 404, "empty"
            return 404, "not found"

    with QueueHTTPServer((host, port), Handler) as server:
        server.serve_forever()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()
