# `linux.py`

Code: [`src/agent_sandbox/linux.py`](../src/agent_sandbox/linux.py). Tests: [`tests/test_attacks.py`](../tests/test_attacks.py).

Python has no functions for namespaces, `pivot_root` or capabilities. This file calls the kernel for them.

## Choices worth knowing

- **Every number is passed as 64 bits.** `syscall` takes any arguments, so nothing checks their size. A shorter number would leave whatever was in the rest of the register.
- **`mount_setattr`, not a remount.** The older way to make a folder read-only does not reach mounts inside it. This one does. It needs Linux 5.12 or newer.
- **"No new privileges" is for ever.** Programs such as `su` normally run as root for everyone. After this switch they do not, and no child can turn it off.

## Check yourself

1. `drop_all_powers` empties the bounding set too. What is it for, when the process has no capabilities left?
2. Why is an error number read at once after a call?
