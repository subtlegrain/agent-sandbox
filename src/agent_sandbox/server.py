"""A small web service, so an agent on another machine or in another language can run code."""

import json
import os
import secrets
import sys
import threading
from dataclasses import asdict, fields
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from agent_sandbox.cgroup import SandboxUnavailable
from agent_sandbox.runner import Limits, run

LARGEST_REQUEST = 10_000_000
MOST = Limits(  # nobody can ask for more than this
    seconds=60, memory=1024**3, processes=256, cpus=2, disk=256 * 1024**2, output=1_000_000
)


def parse(raw: bytes) -> dict[str, Any]:
    """Check everything a stranger sends. The result is ready for `run`."""
    body = json.loads(raw)
    if not isinstance(body, dict) or body.keys() - {"argv", "files", "limits"}:
        raise ValueError("send an object with argv, and if needed files and limits")
    argv, files, wanted = body.get("argv"), body.get("files", {}), body.get("limits", {})
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise ValueError("argv must be a list of strings")
    if not isinstance(files, dict) or not all(isinstance(c, str) for c in files.values()):
        raise ValueError("files must map names to texts")
    if not isinstance(wanted, dict):
        raise ValueError("limits must be an object")
    limits: dict[str, Any] = {}
    for field in fields(Limits):
        value, most = wanted.pop(field.name, None), getattr(MOST, field.name)
        if value is None:
            continue
        # In Python, True is a number too.
        if isinstance(value, bool) or not isinstance(value, int | float) or not 0 < value <= most:
            raise ValueError(f"{field.name} must be above 0 and at most {most}")
        whole = field.name not in ("seconds", "cpus")
        limits[field.name] = int(value) if whole else value
    if wanted:
        raise ValueError(f"unknown limits: {sorted(wanted)}")
    return {"argv": argv, "files": files, "limits": Limits(**limits)}


class Handler(BaseHTTPRequestHandler):
    server: "Server"
    timeout = 30  # a client that sends nothing may not hold a thread for ever

    def do_POST(self) -> None:
        given = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if not secrets.compare_digest(given.encode(), self.server.key.encode()):
            return self.reply(401, {"error": "wrong or missing key"})
        if self.path != "/run":
            return self.reply(404, {"error": "only POST /run exists"})
        size = self.headers.get("Content-Length", "")
        if not size.isdecimal() or int(size) > LARGEST_REQUEST:
            return self.reply(413, {"error": f"send at most {LARGEST_REQUEST} bytes"})
        try:
            request = parse(self.rfile.read(int(size)))
        except ValueError as error:  # broken JSON is one of these too
            return self.reply(400, {"error": str(error)})
        # Refusing at once is better than a queue that grows until everything is slow.
        if not self.server.places.acquire(blocking=False):
            return self.reply(429, {"error": "all places are taken, try again"})
        try:
            self.reply(200, asdict(run(**request)))
        except (SandboxUnavailable, ValueError) as error:
            self.reply(500, {"error": str(error)})
        finally:
            self.server.places.release()

    def reply(self, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any) -> None:
        print(self.address_string(), format % args, file=sys.stderr)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], key: str, at_once: int = 4) -> None:
        if len(key) < 16:
            raise ValueError("the key must have at least 16 characters")
        super().__init__(address, Handler)
        self.key, self.places = key, threading.Semaphore(at_once)


def main() -> None:
    key = os.environ.get("SANDBOX_KEY", "")
    host, port = os.environ.get("SANDBOX_HOST", "127.0.0.1"), int(os.environ.get("PORT", "8080"))
    print(run(["echo", "The sandbox works."]).stdout, end="")  # better to fail now than later
    Server((host, port), key).serve_forever()


if __name__ == "__main__":
    main()
