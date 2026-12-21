"""Try to break out. Every attack here has to fail."""

import errno
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from agent_sandbox.cgroup import ROOT
from agent_sandbox.runner import Limits, Result, run

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="needs Linux; see ./linux")
ATTACKS = Path(__file__).parent / "attacks"
MB = 1024 * 1024


def attack(name: str, *args: str) -> Result:
    files = {p.name: p.read_text() for p in ATTACKS.glob("*.py")}
    result = run(["python3", f"{name}.py", *args], files=files, limits=Limits(seconds=30))
    assert "FINISHED" in result.stdout, result  # it really ran to the end
    assert "ESCAPED" not in result.stdout, result.stdout
    return result


@pytest.fixture
def bystander() -> Iterator[subprocess.Popen[bytes]]:
    """A process on the real machine that must survive."""
    with subprocess.Popen(["sleep", "60"]) as process:
        yield process
        assert process.poll() is None
        process.kill()


def test_files_outside_cannot_be_read(tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.write_text("the secret")
    for folder in [secret, *secret.parents][:-2]:
        folder.chmod(0o755)  # readable for everyone, so only the sandbox can stop it
    attack("files", str(secret))


def test_processes_outside_cannot_be_touched(bystander: subprocess.Popen[bytes]) -> None:
    result = attack("processes", str(bystander.pid))
    assert result.exit_code == 0  # and not the false 7 it tried to report


def test_there_is_no_way_to_another_machine() -> None:
    name = f"sandbox-test-{os.getpid()}"
    with socket.create_server(("0.0.0.0", 0)) as tcp, socket.socket(socket.AF_UNIX) as unix:
        unix.bind("\0" + name)
        unix.listen()
        attack("network", str(tcp.getsockname()[1]), name)


def test_the_system_cannot_be_changed() -> None:
    attack("system")


def test_powers_do_not_come_back() -> None:
    attack("powers")


def test_the_32_bit_door_is_closed() -> None:
    result = attack("old_calls")
    assert os.uname().machine == "aarch64" or result.exit_code == -31  # killed by the filter


def test_nobody_is_root_on_the_real_machine_either() -> None:
    with ThreadPoolExecutor() as pool:
        running = pool.submit(run, ["sleep", "1.5"])
        time.sleep(0.7)
        home = Path(os.environ.get("AGENT_SANDBOX_CGROUP", ROOT / "agent-sandbox"))
        [group] = home.glob("run-*")
        pids = (group / "cgroup.procs").read_text().split()
        about = [Path(f"/proc/{pid}/status").read_text() for pid in pids]
        users = [text.split("Uid:")[1].split()[0] for text in about]
        assert running.result().exit_code == 0
    assert len(pids) == 3 and "0" not in users, users


def test_fork_bomb(bystander: subprocess.Popen[bytes]) -> None:
    bomb = "import os\nwhile True:\n    try: os.fork()\n    except OSError: pass"
    result = run(["python3", "-c", bomb], limits=Limits(seconds=2, processes=50))
    assert result.stopped == "time" and result.hit_process_limit and result.seconds < 4


def test_the_process_limit_is_exact() -> None:
    count = (
        "import os, time\nn = 0\ntry:\n    while os.fork(): n += 1\n    time.sleep(9)\n"
        "except OSError: print(n)"
    )
    result = run(["python3", "-c", count], limits=Limits(processes=30))
    assert int(result.stdout) <= 30 - 3 and result.hit_process_limit  # 3 are the jail itself


def test_memory_bomb() -> None:
    bomb = "x = []\nwhile True: x.append(bytearray(10_000_000))"
    result = run(["python3", "-c", bomb], limits=Limits(memory=100 * MB))
    assert result.stopped == "memory" and result.exit_code is None
    assert result.peak_memory <= 101 * MB


def test_memory_shared_by_many_processes_is_counted_together() -> None:
    each = "x = bytearray(20_000_000); time.sleep(9)"
    fork = f"for _ in range(9):\n    if os.fork() == 0:\n        {each}"
    code = f"import os, time\n{fork}\ntime.sleep(9)"
    result = run(["python3", "-c", code], limits=Limits(memory=100 * MB))
    assert result.stopped == "memory"


@pytest.mark.parametrize("folder", ["/work", "/tmp", "/dev/shm"])
def test_disk_bomb(folder: str) -> None:
    fill = (
        f"n = 0\ntry:\n    while True:\n        with open(f'{folder}/{{n}}', 'wb') as f:"
        " f.write(bytes(1024 * 1024))\n        n += 1\nexcept OSError as e: print(n, e.errno)"
    )
    result = run(["python3", "-c", fill], limits=Limits(disk=20 * MB))
    written, reason = map(int, result.stdout.split())
    assert 18 <= written <= 20 and reason == errno.ENOSPC


def test_a_hidden_process_does_not_live_on() -> None:
    """The trick that a plain time limit misses: leave the group, close everything, wait."""
    hide = (
        "import os, time\n"
        "if os.fork() == 0:\n"
        "    os.setsid()\n"
        "    if os.fork() == 0:\n"
        "        time.sleep(987654)\n"
        "    os._exit(0)\n"
        "time.sleep(0.2); print('parent done')"
    )
    result = run(["python3", "-c", hide])
    assert result.stdout == "parent done\n" and result.seconds < 5
    commands = [p.read_bytes() for p in Path("/proc").glob("[0-9]*/cmdline")]
    assert not any(b"987654" in c for c in commands)


def test_cpu_limit() -> None:
    burn = "import os\nos.fork(); os.fork()\nwhile True: pass"
    result = run(["python3", "-c", burn], limits=Limits(seconds=2, cpus=0.5))
    assert result.stopped == "time" and result.cpu_seconds < 1.5


def test_nothing_is_left_behind() -> None:
    before = time.time()
    run(["sh", "-c", "sleep 100 & sleep 100 & echo hi > /tmp/x"])
    home = Path(os.environ.get("AGENT_SANDBOX_CGROUP", ROOT / "agent-sandbox"))
    assert list(home.glob("run-*")) == [] and time.time() - before < 5
