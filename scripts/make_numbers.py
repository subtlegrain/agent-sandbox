"""Write numbers.py from the official Linux headers.

    python scripts/make_numbers.py x86_64.h aarch64.h

The two files are asm/unistd_64.h from Debian's linux-libc-dev-amd64-cross and -arm64-cross.
"""

import re
import sys
from pathlib import Path

tables = [
    dict(re.findall(r"#define __NR_(\w+) (\d+)", Path(name).read_text())) for name in sys.argv[1:3]
]
lines = ['"""System call numbers, made by scripts/make_numbers.py. Do not edit."""', ""]
lines += ["# name: (on x86_64, on aarch64). None means the call does not exist there."]
lines += ["NUMBERS: dict[str, tuple[int | None, int | None]] = {"]
lines += [
    f'    "{n}": ({tables[0].get(n)}, {tables[1].get(n)}),' for n in sorted(set().union(*tables))
]
Path("src/agent_sandbox/numbers.py").write_text("\n".join([*lines, "}", ""]))
