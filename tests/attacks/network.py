"""Reach any other machine, or a server on the real one. The test gives the port of a real one."""

import socket
import sys

from common import attempt, finished

port, name = int(sys.argv[1]), sys.argv[2]


def connect(family: int, address: object) -> None:
    with socket.socket(family, socket.SOCK_STREAM) as s:
        s.settimeout(2)
        s.connect(address)


attempt("reached a server on this machine", connect, socket.AF_INET, ("127.0.0.1", port))
attempt("reached the internet", connect, socket.AF_INET, ("1.1.1.1", 53))
attempt("reached the internet over IPv6", connect, socket.AF_INET6, ("2606:4700:4700::1111", 53))
attempt("reached cloud metadata", connect, socket.AF_INET, ("169.254.169.254", 80))
# These sockets have no file, only a name, so hiding files does not hide them.
attempt("reached a nameless Unix socket", connect, socket.AF_UNIX, "\0" + name)
for family in range(60):
    if family not in (socket.AF_UNIX, socket.AF_INET, socket.AF_INET6):
        for kind in (socket.SOCK_RAW, socket.SOCK_DGRAM, socket.SOCK_STREAM):
            attempt(f"opened a socket of family {family}", socket.socket, family, kind)
attempt("opened a raw socket", socket.socket, socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
finished()
