"""Runs inside the new process: build the walls, lock the door, then start the program.

The order matters. Every step needs powers that a later step gives up for good.
"""

import base64
import fcntl
import json
import os
import resource
import signal
import socket
import struct
import sys
from pathlib import Path
from typing import Any, NoReturn

from agent_sandbox import linux, seccomp

INSIDE_ID = 1000  # who the program thinks it is
ROOT = "/tmp"  # the new root is put together here, in a mount nobody else sees
DEVICES = ("null", "zero", "full", "random", "urandom")
SYSTEM = ("usr", "bin", "sbin", "lib", "lib64")
SETTINGS = ("alternatives", "ld.so.cache")  # needed to find programs and libraries
SAFE = linux.NO_SETUID | linux.NO_DEVICES


def main() -> None:
    config_fd, status_fd = int(sys.argv[1]), int(sys.argv[2])
    with os.fdopen(config_fd) as f:
        config = json.loads(f.read())
    try:
        become_nobody(config["outside_id"])
        # Read before unshare: right after it, everyone looks like "nobody".
        uid, gid = os.geteuid(), os.getegid()
        linux.unshare(
            linux.NEW_USERS
            | linux.NEW_MOUNTS
            | linux.NEW_PIDS
            | linux.NEW_NETWORK
            | linux.NEW_IPC
            | linux.NEW_HOSTNAME
            | linux.NEW_CGROUP
        )
        set_identity(uid, gid)
        first = os.fork()  # the next process is number 1 in the new list of processes
    except Exception as error:
        stop(status_fd, error)
    if first:
        os.close(status_fd)
        os.waitpid(first, 0)
        os._exit(0)
    try:
        socket.sethostname("sandbox")
        start_loopback()
        build_root(config)
        set_small_limits(config)
        linux.drop_all_powers()
        seccomp.install()
        linux.prctl(linux.PR_SET_DUMPABLE, 0)  # the program may not look into this process
        program = os.fork()
        if program == 0:
            start(config["argv"], config["env"], status_fd)
    except Exception as error:
        stop(status_fd, error)
    # Number 1 adopts every orphan, so it has to collect them until the program itself ends.
    while True:
        pid, status = os.wait()
        if pid == program:
            os.write(status_fd, json.dumps({"exit": os.waitstatus_to_exitcode(status)}).encode())
            os._exit(0)  # and when number 1 ends, the kernel kills everything left


def stop(status_fd: int, error: Exception) -> NoReturn:
    os.write(status_fd, json.dumps({"error": f"{type(error).__name__}: {error}"}).encode())
    os._exit(1)


def become_nobody(outside_id: int) -> None:
    """Stop being root on the real machine, so that even a full escape is not root's."""
    if os.geteuid() == 0:
        os.setgroups([])
        os.setresgid(outside_id, outside_id, outside_id)
        os.setresuid(outside_id, outside_id, outside_id)
        linux.prctl(linux.PR_SET_DUMPABLE, 1)  # changing user hides /proc/self from ourselves


def set_identity(uid: int, gid: int) -> None:
    """Outside we are one ordinary user. Inside, that user is called 1000."""
    Path("/proc/self/setgroups").write_text("deny")
    Path("/proc/self/uid_map").write_text(f"{INSIDE_ID} {uid} 1")
    Path("/proc/self/gid_map").write_text(f"{INSIDE_ID} {gid} 1")


def start_loopback() -> None:
    """The only network left is the one to yourself. Tests that start a local server need it."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        fcntl.ioctl(s, linux.SIOCSIFFLAGS, struct.pack("16sH14x", b"lo", linux.IFF_UP))


def build_root(config: dict[str, Any]) -> None:
    """Put together a new root that holds only what the program should see."""
    # Hold on to the workspace now: the new root covers /tmp, and it may be in there.
    workspace = os.open(config["workspace"], os.O_PATH) if config["workspace"] else None
    linux.mount("none", "/", "", linux.SLAVE | linux.RECURSIVE)  # changes stay in here
    linux.mount("tmpfs", ROOT, "tmpfs", SAFE, "size=1m,mode=755")

    for name in SYSTEM:
        real, new = Path("/", name), Path(ROOT, name)
        if real.is_symlink():
            new.symlink_to(os.readlink(real))
        elif real.is_dir():
            new.mkdir()
            show(str(real), str(new))
    Path(ROOT, "etc").mkdir()
    for name in SETTINGS:
        real, new = Path("/etc", name), Path(ROOT, "etc", name)
        if real.exists():
            new.mkdir() if real.is_dir() else new.touch()
            show(str(real), str(new))
    Path(ROOT, "etc/passwd").write_text(f"user:x:{INSIDE_ID}:{INSIDE_ID}::/work:/bin/sh\n")
    Path(ROOT, "etc/group").write_text(f"user:x:{INSIDE_ID}:\n")
    Path(ROOT, "etc/hosts").write_text("127.0.0.1 localhost sandbox\n")

    Path(ROOT, "dev").mkdir()
    for name in DEVICES:
        Path(ROOT, "dev", name).touch()
        linux.mount(f"/dev/{name}", f"{ROOT}/dev/{name}", "", linux.BIND)
    Path(ROOT, "dev/shm").symlink_to("/tmp")
    Path(ROOT, "dev/fd").symlink_to("/proc/self/fd")

    for name in ("proc", "tmp", "work"):
        Path(ROOT, name).mkdir()
    # A new /proc, or the old one would still list every process on the machine.
    linux.mount("proc", f"{ROOT}/proc", "proc", SAFE | linux.NO_EXEC)
    size = f"size={config['disk']},mode=755"
    linux.mount("tmpfs", f"{ROOT}/tmp", "tmpfs", SAFE, size)
    if workspace is None:
        linux.mount("tmpfs", f"{ROOT}/work", "tmpfs", SAFE, size)
    else:
        linux.mount(f"/proc/self/fd/{workspace}", f"{ROOT}/work", "", linux.BIND)
        linux.protect_mount(f"{ROOT}/work", SAFE)
        os.close(workspace)

    linux.change_root(ROOT)
    for name, content in config["files"].items():
        write_file(name, base64.b64decode(content))
    linux.protect_mount("/", linux.READ_ONLY | SAFE, everything_below=False)
    os.chdir("/work")


def show(real: str, new: str) -> None:
    linux.mount(real, new, "", linux.BIND | linux.RECURSIVE)
    linux.protect_mount(new, linux.READ_ONLY | SAFE)


def write_file(name: str, content: bytes) -> None:
    path = Path("/work", name)
    if ".." in path.parts or not path.is_relative_to("/work"):
        raise ValueError(f"{name} is outside /work")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def set_small_limits(config: dict[str, Any]) -> None:
    """Limits for each process, for things cgroups do not count."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # no memory dumps on disk
    resource.setrlimit(resource.RLIMIT_NOFILE, (1024, 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (config["disk"], config["disk"]))


def start(argv: list[str], env: dict[str, str], status_fd: int) -> NoReturn:
    os.close(status_fd)
    os.setsid()
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # Python ignores it, other programs rely on it
    try:
        os.execvpe(argv[0], argv, env)
    except OSError as error:
        os.write(2, f"{argv[0]}: {error.strerror}\n".encode())
        os._exit(127)


if __name__ == "__main__":
    main()
