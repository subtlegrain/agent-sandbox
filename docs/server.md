# `server.py`

Code: [`src/agent_sandbox/server.py`](../src/agent_sandbox/server.py). Tests: [`tests/test_server.py`](../tests/test_server.py).

A small web service around `run`, for agents on another machine or in another language.

```bash
curl localhost:8080/run -H "Authorization: Bearer $SANDBOX_KEY" \
  -d '{"argv": ["python3", "main.py"], "files": {"main.py": "print(1 + 1)"}, "limits": {"seconds": 5}}'
```

## Choices worth knowing

- **A key is required.** A service that runs anyone's code must never be open by accident, so it does not start without one.
- **Unknown fields are an error.** Someone who writes `limit` and means `limits` should find out, and not run without the limit they wanted.
- **`workspace` is not offered.** It would let a stranger choose a folder on the server.
- **Full means no.** When all places are taken, the answer is 429 at once. A long queue would make everyone wait and run out of memory in the end.
- **Highest limits.** Nobody can ask for more than `MOST`.

## Known limits

- No HTTPS. Put a web server in front of it if it leaves your own machine.
- Text files only.

## Check yourself

1. Why does `parse` refuse `true` as a number of processes?
2. Why does `main` run something before it accepts requests?
