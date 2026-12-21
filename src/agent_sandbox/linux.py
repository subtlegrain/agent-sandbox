"""Call the Linux kernel directly. Python has no functions for most of what a sandbox needs."""

import ctypes
import os
import platform
import struct

from agent_sandbox.numbers import NUMBERS

MACHINE = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine(), platform.machine())

# What a process stops sharing with the rest of the machine.
NEW_MOUNTS, NEW_CGROUP, NEW_HOSTNAME, NEW_IPC = 0x00020000, 0x02000000, 0x04000000, 0x08000000
NEW_USERS, NEW_PIDS, NEW_NETWORK = 0x10000000, 0x20000000, 0x40000000
NEW_ANYTHING = 0x7E020080  # all of the above, and clocks

READ_ONLY, NO_SETUID, NO_DEVICES, NO_EXEC = 1, 2, 4, 8
BIND, RECURSIVE, SLAVE = 0x1000, 0x4000, 0x80000
DETACH = 2

AT_FDCWD, AT_EMPTY_PATH, AT_RECURSIVE = -100, 0x1000, 0x8000
PR_SET_DUMPABLE, PR_SET_SECCOMP, PR_CAPBSET_DROP = 4, 22, 24
PR_SET_NO_NEW_PRIVS = 38
SIOCSIFFLAGS, IFF_UP = 0x8914, 1

_libc = ctypes.CDLL(None, use_errno=True)


def _check(result: int, what: str) -> int:
    if result < 0:
        code = ctypes.get_errno()
        raise OSError(code, f"{what}: {os.strerror(code)}")
    return result


def syscall(name: str, *args: object) -> int:
    number = NUMBERS[name][MACHINE == "aarch64"]
    assert number is not None, f"{name} does not exist on {MACHINE}"
    # Every number as a full 64-bit value: a shorter one would leave rubbish in the upper half.
    full = [ctypes.c_long(a) if isinstance(a, int) else a for a in args]
    return _check(_libc.syscall(ctypes.c_long(number), *full), name)


def unshare(flags: int) -> None:
    _check(_libc.unshare(flags), "unshare")


def mount(source: str, target: str, kind: str, flags: int = 0, options: str = "") -> None:
    result = _libc.mount(
        source.encode(), target.encode(), kind.encode(), ctypes.c_ulong(flags), options.encode()
    )
    _check(result, f"mount {target}")


def protect_mount(path: str, flags: int, everything_below: bool = True) -> None:
    """Add restrictions to a mount. Unlike a remount, this also covers mounts inside it."""
    attributes = ctypes.create_string_buffer(struct.pack("QQQQ", flags, 0, 0, 0))
    below = AT_RECURSIVE if everything_below else 0
    syscall("mount_setattr", AT_FDCWD, path.encode(), below, attributes, 32)


def change_root(new_root: str) -> None:
    """Make a folder the root, and let go of the old one. Unlike chroot, there is no way back."""
    os.chdir(new_root)
    # Stacks the old root on top of the new one, so it needs no folder of its own.
    syscall("pivot_root", b".", b".")
    _check(_libc.umount2(b".", DETACH), "umount old root")
    os.chdir("/")


def prctl(option: int, *args: object) -> int:
    full = [ctypes.c_ulong(a) if isinstance(a, int) else a for a in args]
    full += [ctypes.c_ulong(0)] * (4 - len(full))
    return _check(_libc.prctl(option, *full), f"prctl {option}")


def drop_all_powers() -> None:
    """Give up every capability, for this process and for anything it starts."""
    with open("/proc/sys/kernel/cap_last_cap") as f:
        last = int(f.read())
    for number in range(last + 1):
        prctl(PR_CAPBSET_DROP, number)
    header = ctypes.create_string_buffer(struct.pack("Ii", 0x20080522, 0))
    syscall("capset", header, ctypes.create_string_buffer(24))  # all zeros: nothing allowed
    prctl(PR_SET_NO_NEW_PRIVS, 1)  # setuid programs no longer give any powers
