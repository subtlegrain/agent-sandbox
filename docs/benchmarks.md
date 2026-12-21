# Benchmarks

`./linux uv run python benchmarks/bench.py`, in Docker on a MacBook with an Apple M1 and 8 GB of memory. Expect other numbers on a real Linux server.

## Starting

| Program | Without, p50 | In the sandbox, p50 | p95 |
|---|---|---|---|
| true | 0.3 ms | 75 ms | 136 ms |
| Python hello | 23.0 ms | 123 ms | 138 ms |

Each run costs about 75 to 100 ms. Most of that is starting Python once more to build the walls. With 8 runs at the same time it reached 40 to 50 runs per second.

## Running

| Work | Without | In the sandbox |
|---|---|---|
| 300,000 system calls | 416 ms | 431 ms |
| Pure calculation | 506 ms | 557 ms |

Once a program runs, it is hardly slower. The small difference is about as large as the difference between two runs. The system call filter is cheap because the kernel remembers which calls are always allowed.
