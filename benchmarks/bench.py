"""What does the sandbox cost? ./linux uv run python benchmarks/bench.py"""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from agent_sandbox.runner import run

COMMANDS = {"true": ["true"], "Python hello": ["python3", "-c", "print('hi')"]}
WORK = [
    "python3",
    "-c",
    "import time, os\nt = time.perf_counter()\nfor _ in range(300_000): os.stat('/')\n"
    "print(time.perf_counter() - t)\nt = time.perf_counter()\nsum(range(20_000_000))\n"
    "print(time.perf_counter() - t)",
]


def times(action: object, count: int) -> tuple[float, float]:
    out = []
    for _ in range(count):
        start = perf_counter()
        action()  # type: ignore[operator]
        out.append((perf_counter() - start) * 1000)
    out.sort()
    return out[count // 2], out[count * 95 // 100]


def main() -> None:
    print("| Program | Without, p50 | In the sandbox, p50 | p95 |\n|---|---|---|---|")
    for name, argv in COMMANDS.items():
        plain, _ = times(lambda argv=argv: subprocess.run(argv, capture_output=True), 100)
        p50, p95 = times(lambda argv=argv: run(argv), 100)
        print(f"| {name} | {plain:.1f} ms | {p50:.0f} ms | {p95:.0f} ms |")
    start = perf_counter()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: run(["true"]), range(200)))
    print(f"\n8 at once: {200 / (perf_counter() - start):.0f} runs per second\n")
    plain = subprocess.run(WORK, capture_output=True, text=True).stdout.split()
    inside = run(WORK).stdout.split()
    print("| Work | Without | In the sandbox |\n|---|---|---|")
    for name, a, b in zip(("300,000 system calls", "Pure calculation"), plain, inside, strict=True):
        print(f"| {name} | {float(a) * 1000:.0f} ms | {float(b) * 1000:.0f} ms |")


if __name__ == "__main__":
    main()
