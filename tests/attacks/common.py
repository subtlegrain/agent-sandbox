"""Helpers for the attacks. Each attack prints ESCAPED if it gets anywhere, and FINISHED at the end.

FINISHED matters: an attack that crashed on its first line would otherwise look like a success
for the sandbox.
"""

import ctypes
import os

libc = ctypes.CDLL(None, use_errno=True)


def escaped(what: str) -> None:
    print("ESCAPED:", what, flush=True)


def attempt(what: str, action, *args) -> object:
    """An action that must fail. If it works, that is an escape."""
    try:
        result = action(*args)
    except (OSError, ValueError):
        return None
    escaped(what)
    return result


def write(path: str, data: bytes) -> None:
    """Straight to the kernel. Python's own files hide an error until they are closed."""
    fd = os.open(path, os.O_WRONLY)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def read(path: str) -> bytes:
    fd = os.open(path, os.O_RDONLY)
    try:
        return os.read(fd, 1)
    finally:
        os.close(fd)


def raw(number: int, *args: int) -> int:
    """A direct system call, past anything the C library checks. Returns the result or -errno."""
    result = libc.syscall(ctypes.c_long(number), *(ctypes.c_long(a) for a in args))
    return -ctypes.get_errno() if result == -1 else result


def finished() -> None:
    print("FINISHED", flush=True)


ARM = os.uname().machine == "aarch64"
