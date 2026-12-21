import os
import sys
import time

import pytest

from agent_sandbox.runner import run


def py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_returns_output_and_exit_code() -> None:
    r = run(py("import sys; print('hi'); print('bad', file=sys.stderr); sys.exit(3)"))
    assert (r.exit_code, r.stdout, r.stderr, r.timed_out) == (3, "hi\n", "bad\n", False)


def test_infinite_loop_is_killed() -> None:
    r = run(py("while True: pass"), timeout=0.5)
    assert r.timed_out and r.exit_code == -9 and r.seconds < 3


def test_ignoring_sigterm_does_not_help() -> None:
    code = "import signal, time; signal.signal(15, signal.SIG_IGN); time.sleep(60)"
    assert run(py(code), timeout=0.5).seconds < 3


def test_children_die_too() -> None:
    code = "import subprocess; print(subprocess.Popen(['sleep', '60']).pid, flush=True)"
    child = int(run(py(code)).stdout)
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    pytest.fail("the background child is still running")


def test_huge_output_is_capped_without_freezing() -> None:
    r = run(py("print('x' * 5_000_000)"), max_output=1000)
    assert r.truncated and len(r.stdout) == 1000 and r.exit_code == 0


def test_secrets_in_the_environment_are_not_passed_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_API_KEY", "do-not-leak")
    assert "do-not-leak" not in run(py("import os; print(dict(os.environ))")).stdout
