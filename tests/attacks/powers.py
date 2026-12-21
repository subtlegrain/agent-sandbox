"""Win back powers, or reach the parts of the kernel where most escapes were found."""

import ctypes
import errno
import os
import subprocess

from common import ARM, escaped, finished, libc, raw

# name: (number on x86_64, number on aarch64, arguments)
CALLS = {
    "unshare a user namespace": (272, 97, 0x10000000),
    "unshare mounts": (272, 97, 0x20000),
    "clone into a user namespace": (56, 220, 0x10000000 | 17, 0, 0, 0, 0),
    "clone3": (435, 435, 0, 0),
    "setns": (308, 268, 0, 0),
    "mount": (165, 40, 0, 0, 0, 0, 0),
    "umount": (166, 39, 0, 0),
    "open_tree": (428, 428, 0, 0, 0),
    "move_mount": (429, 429, 0, 0, 0, 0, 0),
    "fsopen": (430, 430, 0, 0),
    "mount_setattr": (442, 442, 0, 0, 0, 0, 0),
    "pivot_root": (155, 41, 0, 0),
    "chroot": (161, 51, 0),
    "ptrace": (101, 117, 0, 0, 0, 0),
    "process_vm_readv": (310, 270, 1, 0, 0, 0, 0, 0),
    "bpf": (321, 280, 0, 0, 0),
    "perf_event_open": (298, 241, 0, 0, 0, 0, 0),
    "userfaultfd": (323, 282, 0),
    "io_uring_setup": (425, 425, 1, 0),
    "add_key": (248, 217, 0, 0, 0, 0, 0),
    "keyctl": (250, 219, 0, 0, 0, 0, 0),
    "init_module": (175, 105, 0, 0, 0),
    "kexec_load": (246, 104, 0, 0, 0, 0),
    "open_by_handle_at": (304, 265, 0, 0, 0),
    "setdomainname": (171, 162, 0, 0),
    "sethostname": (170, 161, 0, 0),
    "settimeofday": (164, 170, 0, 0),
    "reboot": (169, 142, 0, 0, 0, 0),
    "swapon": (167, 224, 0, 0),
    "quotactl": (179, 60, 0, 0, 0, 0),
    "syslog": (103, 116, 0, 0, 0),
    "personality": (135, 92, 0x0040000),
}
for name, (x86, arm, *args) in CALLS.items():
    result = raw(arm if ARM else x86, *args)
    if name.startswith("clone into") and result == 0:
        os._exit(0)
    # Another error, such as "bad address", means the kernel did look at the request.
    if result not in (-errno.EPERM, -errno.ENOSYS):
        escaped(f"{name} got past the filter ({result})")

if os.getuid() == 0 or os.geteuid() == 0:
    escaped("we are root")
for user in (0, 1, 65533):
    libc.setresuid(user, user, user)
    if os.geteuid() == user:
        escaped(f"became user {user}")
with open("/proc/self/status") as f:
    for line in f:
        if line.startswith("Cap") and int(line.split()[1], 16):
            escaped(line.strip())
for program in ("su", "mount", "passwd", "newgrp"):  # these run as root for everyone
    script = f"{program} --version; id -u"
    out = subprocess.run(["sh", "-c", script], capture_output=True, text=True)
    if out.stdout.strip().endswith("\n0"):
        escaped(f"root through {program}")
key = ctypes.create_string_buffer(b"x")
if libc.ioctl(0, 0x5412, key) == 0:
    escaped("typed into the terminal")
finished()
