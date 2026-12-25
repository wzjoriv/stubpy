"""A backend type checkers read only off Windows past its assertion, as trio's backends assert for themselves."""
from __future__ import annotations

import sys
from typing import TYPE_CHECKING


class Waiters:
    """Defined before the assertion (trio's ``EpollWaiters``): every platform has it."""

    count: int = 0


assert not TYPE_CHECKING or sys.platform != "win32"


class Poller:
    def poll(self) -> int:
        return 0
