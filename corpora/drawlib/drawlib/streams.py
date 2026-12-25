"""A class attribute named like a module the class's annotations use (tornado's ``IOStream.socket``)."""
from __future__ import annotations

import socket
from typing import Optional


class Stream:
    socket: Optional[socket.socket]

    def __init__(self, socket: socket.socket, size: int = 0) -> None:
        self.socket = socket

    def peer(self) -> socket.socket:
        assert self.socket is not None
        return self.socket
