# `jail.py`

Code: [`src/agent_sandbox/jail.py`](../src/agent_sandbox/jail.py). Tests: [`tests/test_attacks.py`](../tests/test_attacks.py).

Runs inside the new process. It builds the walls, gives up its powers, and starts the program.

## The order

1. **Become nobody.** If we are root, become an ordinary user first. Even a complete escape is then not root's.
2. **New namespaces.** From here on the process has its own list of processes, network, mounts, users and host name.
3. **Fork.** The next process is number 1 in the new list. When it ends, the kernel kills everything else in there.
4. **Build a new root folder** with only what the program should see, move into it, and let go of the old one.
5. **Give up all powers,** and make sure that no program can win them back.
6. **Close the system calls** that are not on the list.
7. **Fork again and start the program.**

The order matters. Mounting needs powers, so it comes before giving them up. Installing the filter comes last, because it blocks what the steps before it need.

## Choices worth knowing

- **User namespaces give a harmless kind of root.** Inside its own namespace a normal user may mount things and set up a network. Outside it is still nobody.
- **`pivot_root`, not `chroot`.** With `chroot` the old root is still there, and there are well-known ways back to it. Here it is unmounted.
- **Process 1 stays to clean up.** Every orphan becomes its child. It also reports the exit code over a pipe. The program cannot fake that report, because process 1 has made itself unreadable.
- **`/usr` is shared, read-only.** Programs and libraries come from the machine. Home folders, `/etc`, `/var` and all the rest are not there.

## Check yourself

1. What would go wrong if step 6 came before step 4?
2. Why is a new `/proc` needed, and not only a new process namespace?
3. Why two forks and not one?
