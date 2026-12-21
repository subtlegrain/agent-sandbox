# `seccomp.py`

Code: [`src/agent_sandbox/seccomp.py`](../src/agent_sandbox/seccomp.py). Tests: [`tests/test_attacks.py`](../tests/test_attacks.py).

Every program talks to the kernel through system calls. There are more than 350, and a program that calculates something needs maybe 50. Most kernel bugs that allowed an escape were in the rare ones. So this file writes a list, and everything else is refused.

## How it works

The kernel runs a tiny program, the filter, before every system call. It can look at the number of the call and at its arguments, and then allow it, refuse it or kill the process. `build` writes that program.

## Choices worth knowing

- **A list of what is allowed.** Linux keeps getting new calls. A list of forbidden ones would let each new one through.
- **Check the kind of processor first.** The same number means something else for 32-bit programs on the same machine. Without this check a program could use that second door.
- **Three calls are checked more closely.** `clone` may start threads but not namespaces. `socket` may be local or internet. `ioctl` may not type into a terminal.
- **`clone3` "does not exist".** Its options are behind a pointer that a filter cannot follow. When it is missing, the C library uses `clone`.
- **Refuse, do not kill.** Many programs try a call and have a second plan if it fails.

## Known limits

- A filter sees numbers and not what a pointer leads to. It cannot allow a file by its name.
- Programs with unusual needs, such as debuggers, will not work.

## Check yourself

1. Why does "does not exist" work better for `clone3` than "not allowed"?
2. Why must the filter be installed after the powers are gone, or with "no new privileges"?
