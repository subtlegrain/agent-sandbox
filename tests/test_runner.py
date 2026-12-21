"""What honest programs need has to work, and every ending has to be reported correctly."""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from agent_sandbox.cgroup import SandboxUnavailable
from agent_sandbox.runner import Limits, run

linux_only = pytest.mark.skipif(sys.platform != "linux", reason="needs Linux; see ./linux")


def py(code: str) -> list[str]:
    return ["python3", "-c", code]


@pytest.mark.skipif(sys.platform == "linux", reason="only where there is no sandbox")
def test_without_linux_nothing_runs() -> None:
    with pytest.raises(SandboxUnavailable):
        run(["echo", "hi"])


@linux_only
def test_output_and_exit_code() -> None:
    result = run(py("import sys; print('hi'); print('bad', file=sys.stderr); sys.exit(3)"))
    assert (result.exit_code, result.stdout, result.stderr) == (3, "hi\n", "bad\n")
    assert result.stopped is None and not result.truncated and not result.hit_process_limit


@linux_only
def test_other_endings() -> None:
    assert run(py("import os; os.abort()")).exit_code == -6
    missing = run(["no-such-program"])
    assert missing.exit_code == 127 and "no-such-program" in missing.stderr
    slow = run(["sleep", "60"], limits=Limits(seconds=1))
    assert slow.stopped == "time" and slow.exit_code is None and slow.seconds < 3
    loud = run(py("print('x' * 5_000_000)"), limits=Limits(output=1000))
    assert loud.truncated and len(loud.stdout) == 1000 and loud.exit_code == 0


@linux_only
def test_files_go_in_and_vanish() -> None:
    files: dict[str, str | bytes] = {"a.txt": "one", "deep/er/b.bin": b"\x00\xff" * 200_000}
    show = "import os; print(open('a.txt').read(), os.path.getsize('deep/er/b.bin'))"
    assert run(py(show), files=files).stdout == "one 400000\n"
    assert run(["ls", "/work"]).stdout == ""


@linux_only
@pytest.mark.parametrize("name", ["../x", "/etc/x", "a/../../x"])
def test_file_names_cannot_leave_the_folder(name: str) -> None:
    with pytest.raises(SandboxUnavailable, match="outside"):
        run(["true"], files={name: "x"})


@linux_only
def test_a_workspace_keeps_its_changes(tmp_path: Path) -> None:
    (tmp_path / "in.txt").write_text("before")
    if os.geteuid() == 0:
        with pytest.raises(ValueError, match="root"):
            run(["true"], workspace=tmp_path)
        for path in (tmp_path, tmp_path / "in.txt"):
            os.chown(path, 12345, 12345)
    result = run(["sh", "-c", "cat in.txt; echo after > out.txt"], workspace=tmp_path)
    assert result.stdout == "before" and (tmp_path / "out.txt").read_text() == "after\n"
    assert (tmp_path / "out.txt").stat().st_uid == tmp_path.stat().st_uid


@linux_only
def test_our_environment_stays_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_API_KEY", "do-not-leak")
    out = run(["sh", "-c", "env; cat /proc/*/environ | tr '\\0' '\\n'"], env={"MODE": "test"})
    assert "MODE=test" in out.stdout and "do-not-leak" not in out.stdout


@linux_only
def test_ordinary_things_work() -> None:
    """Threads, processes, pipes, files, a local server: a sandbox nobody can use is no use."""
    code = """
import http.server, multiprocessing, pathlib, subprocess, tempfile, threading, urllib.request
assert multiprocessing.Pool(3).map(abs, [-1, -2]) == [1, 2]
server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
threading.Thread(target=server.serve_forever, daemon=True).start()
assert urllib.request.urlopen(f"http://localhost:{server.server_port}").status == 200
assert subprocess.run("echo a | tr a b", shell=True, capture_output=True).stdout == b"b\\n"
with tempfile.TemporaryDirectory() as d:
    pathlib.Path(d, "x").write_text("x")
    pathlib.Path(d, "x").rename(pathlib.Path(d, "y"))
print("all good")
"""
    result = run(py(code))
    assert result.stdout == "all good\n", result


@linux_only
def test_many_at_once() -> None:
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda n: run(py(f"print({n})")).stdout, range(24)))
    assert results == [f"{n}\n" for n in range(24)]
