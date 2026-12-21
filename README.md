# Agent sandbox

Run code written by an AI without trusting it: Linux namespaces, cgroups, seccomp, and hard limits on time, memory and network.

> **Not safe for untrusted code yet.** Only time and output limits exist today. Isolation is the next step in the plan.

## Where it stands

A ticked step is built and tested. The rest is the plan, with the test each step has to pass.

- [x] **Hard time limit and output cap.** Infinite loops, ignored signals and huge output are all stopped.
- [ ] **Namespaces.** The code cannot see other processes, the real files or the network.
- [ ] **Read-only root filesystem.** It can write only to its own work folder, which is deleted after.
- [ ] **cgroups v2.** A memory bomb and a fork bomb are stopped without slowing the machine.
- [ ] **seccomp.** Only listed system calls work; the rest are refused.
- [ ] **No extra powers.** All capabilities dropped, no new privileges, not root outside.
- [ ] **Escape tests.** A folder of real attacks runs in CI on every change.
- [ ] **Small HTTP API.** An agent can send code and get the result back.

## Try it

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run python
```

```python
from agent_sandbox.runner import run

print(run(["python3", "-c", "while True: pass"], timeout=2))
```

## Read the code

Each code file has a page that explains what it does, in what order to read it, why it is built that way and where it falls short. A test fails if a page is missing.

| File | Explained in |
|---|---|
| `src/agent_sandbox/runner.py` | [docs/runner.md](docs/runner.md) |

## Limits

Namespaces, cgroups and seccomp exist only on Linux. On a Mac they need a Linux container or virtual machine; the automatic checks run on Linux. They also share the machine's kernel, so a kernel bug could still allow an escape. Services that run strangers' code often add a virtual machine for that reason.
