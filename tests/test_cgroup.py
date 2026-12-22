import errno
import sys
from pathlib import Path

import pytest

from agent_sandbox import cgroup

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="needs Linux; see ./linux")


class Busy:
    """A group that is still busy for the first tries, because new processes keep appearing."""

    def __init__(self, folder: Path, tries: int) -> None:
        self.tries, self.write = tries, Path.write_text
        (folder / "cgroup.subtree_control").write_text("")
        (folder / "cgroup.procs").write_text("1\n2\n")

    def __call__(self, path: Path, text: str) -> int:
        if path.name == "cgroup.subtree_control" and self.tries:
            self.tries -= 1
            raise OSError(errno.EBUSY, "busy")
        return self.write(path, text)


def test_a_process_that_starts_during_the_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    busy = Busy(tmp_path, tries=3)
    monkeypatch.setattr(Path, "write_text", lambda path, text: busy(path, text))
    cgroup._enable(tmp_path)
    assert (tmp_path / "cgroup.subtree_control").read_text() == "+memory +pids +cpu"


def test_a_group_that_stays_busy_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    busy = Busy(tmp_path, tries=10**6)
    monkeypatch.setattr(Path, "write_text", lambda path, text: busy(path, text))
    with pytest.raises(OSError, match="busy"):
        cgroup._enable(tmp_path)
