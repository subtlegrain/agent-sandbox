"""The list of system calls a sandboxed program may use. Everything else is refused."""

import ctypes
import errno
import struct

from agent_sandbox.linux import MACHINE, NEW_ANYTHING, PR_SET_SECCOMP, prctl
from agent_sandbox.numbers import NUMBERS

# What ordinary programs need: files, memory, threads, time, signals and pipes. A list of what is
# allowed ages well. A list of what is forbidden misses every call that is added later.
ALLOWED = """
read write readv writev pread64 pwrite64 preadv pwritev preadv2 pwritev2 open openat openat2 creat
close close_range lseek dup dup2 dup3 pipe pipe2 fcntl flock fsync fdatasync sync_file_range stat
fstat lstat newfstatat statx access faccessat faccessat2 readlink readlinkat statfs fstatfs
getdents getdents64 getcwd chdir fchdir rename renameat renameat2 mkdir mkdirat rmdir unlink
unlinkat link linkat symlink symlinkat truncate ftruncate fallocate chmod fchmod fchmodat
fchmodat2 chown fchown lchown fchownat umask utime utimes utimensat futimesat fadvise64 readahead
sendfile copy_file_range splice tee vmsplice getxattr lgetxattr fgetxattr listxattr llistxattr
flistxattr inotify_init inotify_init1 inotify_add_watch inotify_rm_watch mmap mprotect munmap
mremap madvise msync mincore brk mlock mlock2 munlock membarrier memfd_create fork vfork execve
execveat exit exit_group wait4 waitid kill tkill tgkill getpid getppid gettid getpgid getpgrp
setpgid getsid setsid getuid geteuid getgid getegid getresuid getresgid getgroups setuid setgid
setreuid setregid setresuid setresgid setfsuid setfsgid capget set_tid_address set_robust_list
get_robust_list rseq futex futex_waitv arch_prctl prctl sched_yield sched_getaffinity
sched_setaffinity sched_getparam sched_getscheduler sched_getattr sched_get_priority_max
sched_get_priority_min getpriority setpriority getcpu rt_sigaction rt_sigprocmask rt_sigreturn
rt_sigpending rt_sigsuspend rt_sigtimedwait rt_sigqueueinfo sigaltstack restart_syscall pause
alarm nanosleep clock_nanosleep clock_gettime clock_getres gettimeofday time times getitimer
setitimer timer_create timer_settime timer_gettime timer_getoverrun timer_delete timerfd_create
timerfd_settime timerfd_gettime select pselect6 poll ppoll epoll_create epoll_create1 epoll_ctl
epoll_wait epoll_pwait epoll_pwait2 eventfd eventfd2 signalfd signalfd4 pidfd_open
pidfd_send_signal socketpair bind listen accept accept4 connect getsockname getpeername sendto
recvfrom sendmsg recvmsg sendmmsg recvmmsg setsockopt getsockopt shutdown uname sysinfo getrlimit
setrlimit prlimit64 getrusage getrandom
""".split()

ARCHITECTURE = {"x86_64": 0xC000003E, "aarch64": 0xC00000B7}

# The filter is a small program that the kernel runs before every system call.
LOAD, EQUAL, AT_LEAST, ANY_BIT, RETURN = 0x20, 0x15, 0x35, 0x45, 0x06
ALLOW, KILL, REFUSE = 0x7FFF0000, 0x80000000, 0x00050000
NUMBER, ARCH, FIRST, SECOND = 0, 4, 16, 24  # where to find things in what the kernel shows us

Step = tuple[int, int, int, int]  # what to do, steps to skip if true, steps if false, a value


def _refuse(code: int) -> Step:
    return (RETURN, 0, 0, REFUSE | code)


def build(machine: str) -> list[Step]:
    def number(name: str) -> int | None:
        return NUMBERS[name][machine == "aarch64"]

    program: list[Step] = [
        # On another architecture the same numbers mean other calls, so check that first.
        (LOAD, 0, 0, ARCH),
        (EQUAL, 1, 0, ARCHITECTURE[machine]),
        (RETURN, 0, 0, KILL),
        (LOAD, 0, 0, NUMBER),
    ]
    if machine == "x86_64":
        program += [(AT_LEAST, 0, 1, 0x40000000), (RETURN, 0, 0, KILL)]  # an old second set

    def only_if(name: str, position: int, checks: list[Step]) -> None:
        """For one call, look at an argument. The checks always end in an answer."""
        if (n := number(name)) is not None:
            program.extend([(EQUAL, 0, len(checks) + 1, n), (LOAD, 0, 0, position), *checks])

    allow: Step = (RETURN, 0, 0, ALLOW)
    # Starting a process or thread is fine. Starting one in new namespaces would hand it powers
    # inside them, and with those a way to reach more of the kernel.
    only_if("clone", FIRST, [(ANY_BIT, 0, 1, NEW_ANYTHING), _refuse(errno.EPERM), allow])
    # clone3 hides its flags behind a pointer, which a filter cannot follow. "Does not exist"
    # makes the C library fall back to clone.
    program += [(EQUAL, 0, 1, NUMBERS["clone3"][0] or 0), _refuse(errno.ENOSYS)]
    # Only local and internet sockets. The rest of the network code is large and rarely used.
    only_if(
        "socket",
        FIRST,
        [(EQUAL, 2, 0, 1), (EQUAL, 1, 0, 2), (EQUAL, 0, 1, 10), allow, _refuse(errno.EAFNOSUPPORT)],
    )
    # TIOCSTI and TIOCLINUX type characters into a terminal, as if the person had.
    only_if(
        "ioctl",
        SECOND,
        [(EQUAL, 1, 0, 0x5412), (EQUAL, 0, 1, 0x541C), _refuse(errno.EPERM), allow],
    )
    for name in ALLOWED:
        if (n := number(name)) is not None:
            program += [(EQUAL, 0, 1, n), allow]
    return [*program, _refuse(errno.EPERM)]


def install() -> None:
    """From here on, this process and everything it starts can use only the calls above."""
    steps = b"".join(struct.pack("HBBI", *step) for step in build(MACHINE))
    code = ctypes.create_string_buffer(steps, len(steps))
    program = struct.pack("HxxxxxxQ", len(steps) // 8, ctypes.addressof(code))
    prctl(PR_SET_SECCOMP, 2, ctypes.create_string_buffer(program, len(program)))
