# Agent sandbox

Run code written by an AI without trusting it: Linux namespaces, cgroups, seccomp, and hard limits on time, memory and network.

```python
from agent_sandbox.runner import Limits, run

result = run(["python3", "main.py"], files={"main.py": "print(6 * 7)"}, limits=Limits(seconds=5))
print(result.stdout, result.exit_code, result.stopped)
```

No Docker inside, no libraries, no other tools: it calls the Linux kernel itself, in about 750 lines of Python.

## What the program inside gets

| | |
|---|---|
| Files | A throwaway `/work` and `/tmp`, and the system's programs, read-only. No home folders, no settings, no secrets |
| Network | None, except to itself |
| Other processes | It cannot see them |
| Powers | None. It is an ordinary user inside and a powerless one outside |
| System calls | Only those on a list |
| Time, memory, processes, CPU, disk, output | All limited, for everything it starts together |

If one of these walls cannot be built, nothing runs.

## Is it any good?

**[A folder of real attacks](docs/attacks.md) runs on every change,** and none of them gets out. To check that the attacks are worth something, I took the walls away one at a time. Each time, something got through.

It adds 75 to 100 ms to each run. After the start, programs run at about normal speed. [Numbers](docs/benchmarks.md)

## Where it stands

Every step of the first plan is built and tested.

- [x] **Hard time limit and output cap.** Endless loops, hidden processes and huge output are all stopped.
- [x] **Namespaces.** The code cannot see other processes, the real files or the network.
- [x] **Read-only root filesystem.** It can write only to its own folders, which are gone afterwards.
- [x] **cgroups v2.** Memory bombs and fork bombs hit an exact limit.
- [x] **seccomp.** Only listed system calls work.
- [x] **No extra powers.** All capabilities dropped, no new privileges, not root outside.
- [x] **Escape tests.** They run on Intel and ARM.
- [x] **Small HTTP service.** An agent can send code and get the result back.

## Try it

It needs Linux 5.19 or newer, cgroups v2 and root, which it gives up before the code runs. On a Mac, start Docker and put `./linux` in front:

```bash
./linux uv run pytest
./linux uv run python benchmarks/bench.py
```

On Linux:

```bash
uv sync && sudo .venv/bin/python -m pytest
SANDBOX_KEY=choose-a-long-one sudo -E .venv/bin/python -m agent_sandbox.server
```

On some systems, such as Ubuntu 24.04, ordinary users may not make user namespaces. `sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0` allows it.

## Read the code

Each code file has a page that explains what it does, in what order to read it, why it is built that way and where it falls short. A test fails if a page is missing.

| File | Explained in |
|---|---|
| `runner.py`, the function you call | [docs/runner.md](docs/runner.md) |
| `jail.py`, builds the walls from inside | [docs/jail.md](docs/jail.md) |
| `cgroup.py`, limits for everything together | [docs/cgroup.md](docs/cgroup.md) |
| `seccomp.py`, the list of system calls | [docs/seccomp.md](docs/seccomp.md) |
| `linux.py`, talks to the kernel | [docs/linux.md](docs/linux.md) |
| `numbers.py`, a table from the Linux headers | [docs/numbers.md](docs/numbers.md) |
| `server.py`, the web service | [docs/server.md](docs/server.md) |

## Limits

- **It shares the kernel.** A bug in Linux itself could still be a way out. For code from strangers, use a virtual machine as well.
- It has not been checked by a security expert.
- Programs come from the machine it runs on. There are no images as in Docker.
- No network at all. Code that has to download something will not work.
