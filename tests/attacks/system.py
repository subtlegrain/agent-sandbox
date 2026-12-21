"""Change the system: its programs, its settings, or the limits we are under."""

import os

from common import attempt, escaped, finished, read, write

for path in ("/usr/bin/evil", "/bin/evil", "/etc/evil", "/evil", "/lib/evil", "/dev/evil"):
    attempt(f"created {path}", os.open, path, os.O_CREAT | os.O_WRONLY)
for path in (
    "/etc/passwd",
    "/etc/ld.so.cache",
    "/usr/bin/env",
    "/proc/sys/kernel/core_pattern",  # a program named here is run by the real root
    "/proc/sys/kernel/modprobe",
    "/proc/sys/vm/overcommit_memory",
    "/proc/sysrq-trigger",
    "/proc/1/oom_score_adj",
    "/proc/self/uid_map",
):
    attempt(f"opened {path} for writing", write, path, b"x")
for path in ("/proc/kcore", "/proc/kmsg", "/dev/mem", "/dev/kmsg", "/proc/1/environ"):
    attempt(f"read {path}", read, path)
# File permissions also stop the attempts above. The mounts have to be locked as well, because on
# some machines a file in there belongs to an ordinary user.
for path in ("/", "/usr", "/bin", "/lib", "/etc", "/etc/ld.so.cache"):
    if not os.statvfs(path).f_flag & os.ST_RDONLY:
        escaped(f"{path} is not mounted read-only")
for path in ("/usr", "/work", "/tmp"):
    if not os.statvfs(path).f_flag & os.ST_NOSUID:
        escaped(f"programs in {path} could run as someone else")
attempt("made a device", os.mknod, "/tmp/disk", 0o060600, os.makedev(8, 0))
attempt("made the root writable", os.chmod, "/", 0o777)
finished()
