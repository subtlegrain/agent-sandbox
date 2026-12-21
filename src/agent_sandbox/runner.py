"""Run a command with a hard time limit and an output cap. NOT a sandbox yet: see docs/runner.md."""

import contextlib
import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import IO


@dataclass(frozen=True)
class Result:
    exit_code: int  # negative means killed by that signal, for example -9
    stdout: str
    stderr: str
    timed_out: bool
    truncated: bool
    seconds: float


class _Drain(threading.Thread):
    """Keep reading a pipe to the end, but keep only the first `cap` bytes."""

    def __init__(self, pipe: IO[bytes], cap: int) -> None:
        super().__init__(daemon=True)
        self.pipe, self.cap, self.kept, self.truncated = pipe, cap, bytearray(), False
        self.start()

    def run(self) -> None:
        # Stopping at the cap would leave the pipe full and freeze the child, so read on and drop.
        while data := os.read(self.pipe.fileno(), 65536):
            room = self.cap - len(self.kept)
            self.kept += data[:room]
            self.truncated |= len(data) > room


def _kill_group(pid: int) -> None:
    # Both errors mean nothing is left to kill. macOS reports the second for a finished process.
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pid, signal.SIGKILL)


def run(argv: list[str], *, timeout: float = 10, max_output: int = 64_000) -> Result:
    """Run `argv` and always come back within about `timeout` seconds."""
    start = time.monotonic()
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,  # its own process group, so its children can be killed with it
        env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"},  # never pass on API keys
    )
    assert proc.stdout and proc.stderr
    out, err = _Drain(proc.stdout, max_output), _Drain(proc.stderr, max_output)
    timed_out = False
    try:
        proc.wait(timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
    _kill_group(proc.pid)  # also after a normal exit: it may have left children behind
    proc.wait()
    for drain in (out, err):
        drain.join(1)  # a child that escaped the group could hold the pipe open for ever
    return Result(
        exit_code=proc.returncode,
        stdout=bytes(out.kept).decode(errors="replace"),
        stderr=bytes(err.kept).decode(errors="replace"),
        timed_out=timed_out,
        truncated=out.truncated or err.truncated,
        seconds=time.monotonic() - start,
    )
