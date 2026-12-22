"""Limit memory, processes and CPU for a whole group of processes, and kill all of it at once."""

import contextlib
import errno
import os
import time
import uuid
from pathlib import Path

ROOT = Path("/sys/fs/cgroup")
NEEDED = ("memory", "pids", "cpu")


class SandboxUnavailable(Exception):
    """This machine cannot isolate code properly. Nothing was run."""


def _home() -> Path:
    """The folder that holds one group for each run. Set AGENT_SANDBOX_CGROUP to choose another."""
    home = Path(os.environ.get("AGENT_SANDBOX_CGROUP", ROOT / "agent-sandbox"))
    try:
        home.mkdir(exist_ok=True)
        for folder in (home.parent, home):
            _enable(folder)
    except OSError as error:
        raise SandboxUnavailable(
            f"cannot set limits in {home}: {error}. It needs cgroups v2 and root, "
            "or a folder that was handed to this user."
        ) from error
    return home


def _enable(folder: Path) -> None:
    switch = folder / "cgroup.subtree_control"
    if set(NEEDED) <= set(switch.read_text().split()):
        return
    wanted = " ".join(f"+{name}" for name in NEEDED)
    for tries_left in reversed(range(50)):
        try:
            switch.write_text(wanted)
            return
        except OSError as error:
            if error.errno != errno.EBUSY or not tries_left:
                raise
        # A group with limits for its children may not hold processes itself. In a container the
        # top group does, so they move one level down. A process that starts in the meantime makes
        # the group busy again, so this is repeated until it is empty for a moment.
        inner = folder / "everything-else"
        inner.mkdir(exist_ok=True)
        for pid in (folder / "cgroup.procs").read_text().split():
            with contextlib.suppress(ProcessLookupError):  # it ended in the meantime
                (inner / "cgroup.procs").write_text(pid)


class Cgroup:
    def __init__(self, memory: int, processes: int, cpus: float) -> None:
        self.path = _home() / f"run-{uuid.uuid4().hex}"
        self.path.mkdir()
        try:
            self._set("memory.max", str(memory))
            if (self.path / "memory.swap.max").exists():
                self._set("memory.swap.max", "0")  # else the limit only makes everything slow
            self._set("memory.oom.group", "1")  # out of memory ends the run, not a random part
            self._set("pids.max", str(processes))
            self._set("cpu.max", f"{int(cpus * 100_000)} 100000")
        except OSError:
            self.path.rmdir()
            raise

    def _set(self, name: str, value: str) -> None:
        (self.path / name).write_text(value)

    def _read(self, name: str) -> dict[str, int]:
        rows = (line.split() for line in (self.path / name).read_text().splitlines())
        return {key: int(value) for key, value in rows}

    def add(self, pid: int) -> None:
        self._set("cgroup.procs", str(pid))

    def kill(self) -> None:
        """End every process inside, also those that left their parent or their session."""
        self._set("cgroup.kill", "1")

    def ran_out_of_memory(self) -> bool:
        return self._read("memory.events")["oom_kill"] > 0

    def ran_out_of_processes(self) -> bool:
        return self._read("pids.events")["max"] > 0

    def peak_memory(self) -> int:
        return int((self.path / "memory.peak").read_text())

    def cpu_seconds(self) -> float:
        return self._read("cpu.stat")["usage_usec"] / 1_000_000

    def remove(self) -> None:
        end = time.monotonic() + 5
        while True:
            try:
                self.path.rmdir()
                return
            except OSError as error:
                # Killed processes take a moment to disappear.
                if error.errno != errno.EBUSY or time.monotonic() > end:
                    raise
            time.sleep(0.002)
