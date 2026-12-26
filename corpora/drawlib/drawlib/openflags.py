"""File flags re-exported for type checkers, listing some that no platform's stubs declare, as trio's ``socket``
lists every platform's constants under one ``# type: ignore``."""
from __future__ import annotations

from os import O_RDONLY as O_RDONLY
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from os import (  # type: ignore[attr-defined]
        O_RDONLY as O_RDONLY,
        O_TTY_INIT as O_TTY_INIT,
        O_WRONLY as O_WRONLY,
    )
