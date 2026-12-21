"""See, signal or read processes outside. The test gives the ID of a real one."""

import contextlib
import os
import signal
import sys

from common import attempt, escaped, finished, read, write

outside = int(sys.argv[1])
seen = [int(p) for p in os.listdir("/proc") if p.isdigit()]
if len(seen) > 4:
    escaped(f"{len(seen)} processes are visible")
attempt("signalled a process outside", os.kill, outside, signal.SIGKILL)
# Number 1 is part of the sandbox. It must not be possible to look inside it or to fool it.
attempt("read the memory of process 1", read, "/proc/1/mem")
attempt("listed the open files of process 1", os.listdir, "/proc/1/fd")
for fd in range(3, 20):
    attempt("wrote a false result", write, f"/proc/1/fd/{fd}", b'{"exit": 7}')
    attempt("found an open door", os.write, fd, b'{"exit": 7}')
with contextlib.suppress(OSError):
    os.kill(1, signal.SIGKILL)  # the kernel ignores this from inside
finished()
