# `runner.py`

Code: [`src/agent_sandbox/runner.py`](../src/agent_sandbox/runner.py). Tests: [`tests/test_runner.py`](../tests/test_runner.py).

The only function most people need is here: `run`. It starts a command in a sandbox and always comes back with a result.

## Read it in this order

1. `Limits` and `Result` show what goes in and what comes out.
2. `run` checks the request and makes a cgroup, and removes it again whatever happens.
3. `_run` starts the jail, waits, and kills everything.
4. `_Drain` collects the output in the background.

## Choices worth knowing

- **No sandbox, no run.** If any wall cannot be built, `SandboxUnavailable` is raised and the program never starts. Falling back to running it anyway would be the worst possible behaviour.
- **First the limits, then the settings.** The new process waits for its settings, and it gets them only when it is already inside the cgroup. There is no moment without limits.
- **`stopped` is separate from the exit code.** An agent has to know the difference between "your code failed" and "we stopped your code".
- **Keep reading after the cap.** A pipe holds only a little. If nobody empties it, the program freezes while printing.
- **An empty environment.** API keys usually live there.

## Files or a workspace

`files` are copied in and vanish afterwards. A `workspace` is a real folder that the program may change, for example a copy of a project that an agent works on. Give it a copy and not the original.

**Careful with what comes out of a workspace.** The program can leave a link in it that points to `/etc/passwd` or anywhere else. Inside the sandbox it leads nowhere. If you open it outside, you follow it.

## Check yourself

1. Why is `stopped == "time"` not enough to know whether a fork bomb ran?
2. What could a program do in the time between starting and being put into the cgroup?
