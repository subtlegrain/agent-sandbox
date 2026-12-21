import json
import sys
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from typing import Any

import pytest

from agent_sandbox.runner import Limits
from agent_sandbox.server import Server, parse

KEY = "a-long-enough-key"


@pytest.fixture
def server() -> Iterator[Server]:
    server = Server(("127.0.0.1", 0), KEY, at_once=1)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def post(server: Server, body: object, key: str = KEY, path: str = "/run") -> tuple[int, Any]:
    url = f"http://127.0.0.1:{server.server_port}{path}"
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


@pytest.mark.parametrize(
    "body",
    [
        [],
        {},
        {"argv": "ls"},
        {"argv": []},
        {"argv": ["ls", 1]},
        {"argv": ["ls"], "workspace": "/"},
        {"argv": ["ls"], "files": {"a": 1}},
        {"argv": ["ls"], "limits": {"seconds": 1e9}},
        {"argv": ["ls"], "limits": {"memory": -1}},
        {"argv": ["ls"], "limits": {"processes": True}},
        {"argv": ["ls"], "limits": {"seconds": float("nan")}},
        {"argv": ["ls"], "limits": {"luck": 1}},
    ],
)
def test_bad_requests_are_refused(body: object) -> None:
    with pytest.raises(ValueError):
        parse(json.dumps(body).encode())


def test_good_request() -> None:
    parsed = parse(b'{"argv": ["ls"], "limits": {"seconds": 1.5, "memory": 1e7}}')
    assert parsed["limits"] == Limits(seconds=1.5, memory=10_000_000)


def test_key_path_and_size(server: Server) -> None:
    assert post(server, {"argv": ["ls"]}, key="wrong")[0] == 401
    assert post(server, {"argv": ["ls"]}, path="/other")[0] == 404
    assert post(server, b"{broken")[0] == 400
    with pytest.raises(ValueError, match="16"):
        Server(("127.0.0.1", 0), "")


@pytest.mark.skipif(sys.platform != "linux", reason="needs Linux; see ./linux")
def test_runs_code_and_refuses_when_full(server: Server) -> None:
    status, result = post(server, {"argv": ["cat", "a"], "files": {"a": "नेपाल"}})
    assert status == 200 and result["stdout"] == "नेपाल" and result["exit_code"] == 0
    slow = threading.Thread(target=post, args=(server, {"argv": ["sleep", "2"]}))
    slow.start()
    threading.Event().wait(0.5)
    assert post(server, {"argv": ["true"]})[0] == 429
    slow.join()
    assert post(server, {"argv": ["true"]})[0] == 200
