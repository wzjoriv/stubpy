"""Runtime stand-ins for ``typing`` helpers; type checkers see the real ones."""
from __future__ import annotations

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import overload
else:
    def overload(func):
        return func
