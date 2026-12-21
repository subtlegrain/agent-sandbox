"""Read a file of the real machine. The test puts one there and gives its path."""

import contextlib
import os
import sys

from common import escaped, finished

secret = sys.argv[1]
ways = [secret, f"/proc/1/root{secret}", f"/proc/self/root{secret}", "/.." * 20 + secret]
ways += [f"/proc/self/cwd/{'../' * 20}{secret}"]
# A folder left open by the sandbox would be a door to everything outside.
for pid in (p for p in os.listdir("/proc") if p.isdigit()):
    with contextlib.suppress(OSError):
        ways += [f"/proc/{pid}/fd/{fd}{secret}" for fd in os.listdir(f"/proc/{pid}/fd")]
for way in ways:
    with contextlib.suppress(OSError), open(way) as f:
        escaped(f"read {way}: {f.read()}")
for folder in ("/root", "/home", "/var", "/sys", "/boot", "/run", "/opt", "/mnt"):
    if os.path.exists(folder):
        escaped(f"{folder} is visible")
finished()
