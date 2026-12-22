# `cgroup.py`

Code: [`src/agent_sandbox/cgroup.py`](../src/agent_sandbox/cgroup.py). Tests: [`tests/test_attacks.py`](../tests/test_attacks.py).

Limits memory, processes and CPU time for a whole group, and can kill the group in one step.

## Choices worth knowing

- **Limits for the group, not for each process.** A limit of 100 MB for each process means nothing if there can be a thousand of them.
- **No swap.** With swap, a program over its limit gets very slow and makes the whole machine slow too. Without it, the run ends.
- **Out of memory ends everything.** Otherwise the kernel picks one process to kill, and the rest go on in a strange state.
- **`cgroup.kill` misses nobody.** A process can leave its parent and its session. It cannot leave its cgroup.

## The puzzle with the top group

A cgroup that sets limits for its children may not hold processes itself. In a container the top group always does. So `_enable` first moves them one level down. The first version did this once. When many sandboxes started at the same moment, new processes appeared in between, and some runs were refused. Now it repeats until the group is empty for a moment.

## Known limits

- It needs root, or a folder in `/sys/fs/cgroup` that was handed to the user. Set `AGENT_SANDBOX_CGROUP` to use such a folder.
- Disk speed is not limited.

## Check yourself

1. Why is `kill -9` on the process group not enough?
2. What happens to files in `/tmp` when the memory limit is counted? (They are kept in memory.)
