# `numbers.py`

Code: [`src/agent_sandbox/numbers.py`](../src/agent_sandbox/numbers.py). Tests: [`tests/test_attacks.py`](../tests/test_attacks.py).

A table: the number of every system call, on both kinds of processor. [`scripts/make_numbers.py`](../scripts/make_numbers.py) writes it from the official Linux headers.

The numbers differ between processors. On an Intel or AMD machine `read` is 0, on an ARM machine it is 63. A typing mistake here would open the wrong door without any error, so nobody types them.
