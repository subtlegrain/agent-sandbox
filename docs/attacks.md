# The attacks

Code: [`tests/attacks`](../tests/attacks) and [`tests/test_attacks.py`](../tests/test_attacks.py). They run on every change.

Each attack tries many ways to get out and prints ESCAPED for each one that works. It also prints FINISHED at the end. Without that, an attack that crashed in its first line would look like a success for the sandbox.

| Attack | What it tries |
|---|---|
| `files.py` | Read a file outside: directly, through `/proc`, with `../..`, and through folders somebody left open |
| `processes.py` | See, signal or read other processes, and fake the exit code |
| `network.py` | Reach the internet, a server on the same machine, cloud metadata, a Unix socket without a file, and 57 rare kinds of socket |
| `system.py` | Change programs, settings or kernel switches, and make devices |
| `powers.py` | 32 dangerous system calls, becoming root, `su` and similar programs |
| `old_calls.py` | The second, 32-bit set of system calls on Intel and AMD |
| In the test file | A fork bomb, memory bombs, disk bombs, hiding from the time limit, using too much CPU |

## Does every wall do something?

To find out, each wall was taken away in a copy of the code, one at a time, and the attacks ran again.

| Wall taken away | What got through |
|---|---|
| Network namespace | A server and a nameless Unix socket on the real machine were reached |
| Process namespace | Other processes were visible |
| Own root folder | 11 places outside were visible or readable |
| Letting go of the old root | The secret file was read with `../..` |
| Read-only system folders | Folders were writable for whoever owns them |
| Read-only root folder | Files were created in `/dev`, `/etc` and `/` |
| System call filter | Rare sockets and dangerous calls reached the kernel |
| Giving up powers | Powers were left that a program could use |
| Checking the options of `clone` | A new user namespace was made |
| Checking the kind of socket | Rare sockets were opened |
| Hiding process 1 | Its open files could be listed |
| Becoming nobody | Root on the real machine, and process 1 readable |
| Memory, process, CPU and disk limits | Each bomb went past its limit |
| Killing the whole group | The run never came back |

The first time, three of these made no test fail: read-only system folders, the process limit and the disk limit. The tests only checked that some limit was hit, or something else happened to block the attack. They are exact now.

## What this does not prove

That these attacks fail does not mean that all attacks fail. The program still talks to the same kernel as everything else, and a bug in one of the allowed calls could be a way out. For code from strangers, run this inside a virtual machine as well. For code from an AI agent on your own machine, which makes mistakes far more often than it attacks, these walls stop what usually goes wrong.
