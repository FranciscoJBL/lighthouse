"""Loopback-only, read-only stream of a single run. Never serve the results directory."""

import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .observe import LEGACY_PRIVATE, PRIVATE


def page(raw=None):
    template = Path(__file__).with_name("monitor.html").read_text(encoding="utf-8")
    # Do not let an untrusted message end the data block.
    # JSON strings can contain Unicode line separators. Only LF delimits records.
    payload = "null" if raw is None else "[" + ",".join(raw.rstrip("\n").split("\n")) + "]"
    return template.replace("__JOURNAL__", payload.replace("<", "\\u003c").replace(">", "\\u003e")
                            .replace("&", "\\u0026"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        prefix = self.server.prefix
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(403)
            return
        if self.path not in (prefix, prefix + "stream"):
            self.send_error(404)
            return
        live = self.path != prefix
        self.send_response(200)
        self.send_header("Content-Type", ("text/event-stream" if live else "text/html") + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if not live:
            self.wfile.write(page().encode())
            return
        try:
            after = int(self.headers.get("Last-Event-ID", "0"))
            self.stream(after)
        except (OSError, ValueError):
            return

    def stream(self, after):
        path = self.server.source
        offset = 0
        last = 0
        while True:
            if path.is_symlink() or path.parent.is_symlink():
                return
            if path.is_file():
                with path.open("rb") as source:
                    source.seek(offset)
                    for raw in source:
                        if not raw.endswith(b"\n"):
                            break
                        offset += len(raw)
                        row = json.loads(raw)
                        if row["seq"] > after:
                            self.wfile.write(b"id: %d\ndata: " % row["seq"] + raw + b"\n")
                            last = time.monotonic()
                        if row["type"] == "end":
                            return
            if time.monotonic() - last > 5:
                self.wfile.write(b": waiting\n\n")
                last = time.monotonic()
            time.sleep(0.1)


class Server(ThreadingHTTPServer):
    def __init__(self, directory, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        root = Path(directory).resolve()
        self.source = root / PRIVATE / "trace.jsonl"
        legacy = root / LEGACY_PRIVATE / "trace.jsonl"
        if not self.source.parent.exists() and legacy.is_file():
            self.source = legacy
        self.prefix = "/" + secrets.token_urlsafe(20) + "/"
        self.url = f"http://127.0.0.1:{self.server_port}{self.prefix}"


def watch(directory, port=0):
    if not 0 <= port <= 65535:
        raise ValueError("Invalid watch port")
    with Server(directory, port) as server:
        print(server.url, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
