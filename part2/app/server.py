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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .queue import join, take


class QueueHTTPServer(ThreadingHTTPServer):
    request_queue_size = 256


def serve(host: str, port: int, data_dir: str) -> None:
    """Listen until the process is stopped."""
    queue_path = Path(data_dir) / "queue.txt"

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status: int, text: str) -> None:
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                self.respond(200, "ok")
            else:
                self.respond(404, "not found")

        def do_POST(self) -> None:
            if self.path == "/join":
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if size <= 0:
                        raise ValueError("missing body")
                    payload = json.loads(self.rfile.read(size).decode("utf-8"))
                    if not isinstance(payload, dict) or "name" not in payload:
                        raise ValueError("missing name")
                    ticket = join(queue_path, payload["name"])
                except ValueError:
                    self.respond(400, "invalid name")
                else:
                    self.respond(200, str(ticket))
            elif self.path == "/next":
                try:
                    name = take(queue_path)
                except LookupError:
                    self.respond(404, "empty")
                else:
                    self.respond(200, name)
            else:
                self.respond(404, "not found")

    with QueueHTTPServer((host, port), Handler) as server:
        server.serve_forever()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()
