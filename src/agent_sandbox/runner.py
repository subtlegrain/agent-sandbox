"""Run code nobody has checked, and always come back with a result."""

import base64
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from agent_sandbox.cgroup import Cgroup, SandboxUnavailable

OUTSIDE_ID = 65533  # the powerless user on the real machine that root turns into


@dataclass(frozen=True)
class Limits:
    seconds: float = 10  # by the clock, so sleeping counts too
    memory: int = 512 * 1024 * 1024  # bytes, for all processes together, files in /tmp included
    processes: int = 64  # threads count as well
    cpus: float = 1.0
    disk: int = 64 * 1024 * 1024  # bytes in /work and again in /tmp, and for any one file
    output: int = 64_000  # bytes kept of stdout, and of stderr


@dataclass(frozen=True)
class Result:
    exit_code: int | None  # negative means killed by that signal. None if we stopped it
    stdout: str
    stderr: str
    stopped: str | None  # why we ended it: "time", "memory", or None if it ended by itself
    truncated: bool
    seconds: float
    cpu_seconds: float
    peak_memory: int
    hit_process_limit: bool


class _Drain(threading.Thread):
    """Keep reading a pipe to the end, but keep only the first `cap` bytes."""

    def __init__(self, pipe: IO[bytes], cap: int) -> None:
        super().__init__(daemon=True)
        self.pipe, self.cap, self.kept, self.truncated = pipe, cap, bytearray(), False
        self.start()

    def run(self) -> None:
        # Stopping at the cap would leave the pipe full and freeze the program: read on and drop.
        while data := os.read(self.pipe.fileno(), 65536):
            room = self.cap - len(self.kept)
            self.kept += data[:room]
            self.truncated |= len(data) > room

    def text(self) -> str:
        self.join()  # ends for sure: every process that could write is dead by now
        self.pipe.close()
        return bytes(self.kept).decode(errors="replace")


def run(
    argv: list[str],
    *,
    files: Mapping[str, str | bytes] | None = None,
    workspace: Path | None = None,
    env: Mapping[str, str] | None = None,
    limits: Limits = Limits(),
) -> Result:
    """Run `argv` in a sandbox, in the folder /work.

    `files` are put into /work first, and vanish afterwards. Or give a `workspace`: that real
    folder becomes /work, and what the program changes in it stays.
    """
    if sys.platform != "linux":
        raise SandboxUnavailable("namespaces, cgroups and seccomp exist only on Linux")
    if not argv:
        raise ValueError("argv is empty")
    if files and workspace:
        raise ValueError("give either files or a workspace")
    config = {
        "argv": argv,
        "env": {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/work", "LANG": "C.UTF-8"}
        | dict(env or {}),
        "files": {n: base64.b64encode(_bytes(c)).decode() for n, c in (files or {}).items()},
        "workspace": str(workspace.resolve(strict=True)) if workspace else None,
        "outside_id": _outside_id(workspace),
        "disk": limits.disk,
    }
    group = Cgroup(limits.memory, limits.processes, limits.cpus)
    try:
        return _run(config, limits, group)
    finally:
        group.kill()
        group.remove()


def _bytes(content: str | bytes) -> bytes:
    return content.encode() if isinstance(content, str) else content


def _outside_id(workspace: Path | None) -> int:
    """Who the program is on the real machine. To change a workspace it must be its owner."""
    if os.geteuid() != 0:
        return os.geteuid()
    if workspace is None:
        return OUTSIDE_ID
    owner = workspace.stat().st_uid
    if owner == 0:
        raise ValueError(f"{workspace} belongs to root; give it to an ordinary user first")
    return owner


def _run(config: dict[str, Any], limits: Limits, group: Cgroup) -> Result:
    config_read, config_write = os.pipe()
    status_read, status_write = os.pipe()
    start = time.monotonic()
    jail = subprocess.Popen(
        [sys.executable, "-I", "-m", "agent_sandbox.jail", str(config_read), str(status_write)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        pass_fds=(config_read, status_write),
        start_new_session=True,
        env={},  # nothing of ours goes in, and API keys least of all
    )
    os.close(config_read)
    os.close(status_write)
    assert jail.stdout and jail.stderr
    out, err = _Drain(jail.stdout, limits.output), _Drain(jail.stderr, limits.output)
    timed_out = False
    try:
        # The jail waits for its settings, so it is inside the limits before it does anything.
        group.add(jail.pid)
        with os.fdopen(config_write, "w") as f:
            f.write(json.dumps(config))
        try:
            jail.wait(max(0.0, start + limits.seconds - time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
    finally:
        group.kill()
        jail.wait()
    seconds = time.monotonic() - start
    with os.fdopen(status_read) as f:
        status = json.loads(f.read() or "{}")
    stdout, stderr = out.text(), err.text()
    if "error" in status:
        raise SandboxUnavailable(f"could not build the sandbox: {status['error']}")
    no_memory = group.ran_out_of_memory()
    if not status and not timed_out and not no_memory:
        raise SandboxUnavailable(f"the sandbox ended without a result: {stderr[-500:]}")
    return Result(
        exit_code=None if timed_out or no_memory else status["exit"],
        stdout=stdout,
        stderr=stderr,
        stopped="memory" if no_memory else "time" if timed_out else None,
        truncated=out.truncated or err.truncated,
        seconds=seconds,
        cpu_seconds=group.cpu_seconds(),
        peak_memory=group.peak_memory(),
        hit_process_limit=group.ran_out_of_processes(),
    )
