"""The native backend."""
from __future__ import annotations


class Event:
    """A device event."""

    def wait(self, timeout: float) -> bool:
        return True


def start(device: int) -> str:
    return f"device {device}"
