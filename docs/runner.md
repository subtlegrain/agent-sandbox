# `runner.py`

Code: [`src/agent_sandbox/runner.py`](../src/agent_sandbox/runner.py). Tests: [`tests/test_runner.py`](../tests/test_runner.py).

This file runs a command and makes sure it always comes back: no endless loops, no endless output.

**It is not a sandbox yet.** The command can still read your files and use the network.

## Read it in this order

1. `Result` is what the caller gets. `timed_out` and `truncated` are separate from the exit code, so an agent can tell "your code failed" from "we stopped your code".
2. `run` starts the command, waits up to the limit, then kills the whole group.
3. `_kill_group` ends every process in the group, not only the first one.
4. `_Drain` reads the output in the background.

## Choices worth knowing

- **SIGKILL, not SIGTERM.** A program can ignore SIGTERM. It cannot ignore SIGKILL.
- **Kill the group, not the process.** Code can start children. Killing only the parent leaves them running.
- **Keep reading after the cap.** A pipe holds only a small amount. If nobody reads it, the program freezes while writing, and a fast program looks like a slow one.
- **A clean environment.** Your API keys often live in environment variables. The command gets only `PATH` and `LANG`.

## The hole that is left

A child can call `setsid` to start its own group, and then the kill misses it. Nothing in this file can fix that. A PID namespace does: when its first process dies, Linux kills everything inside. That is why namespaces come next.

## Check yourself

1. Why does `run` kill the group even when the command finished normally?
2. What happens without `_Drain` when a program prints 5 MB?
3. Why is a time limit alone not enough to stop a program that uses all the memory?
