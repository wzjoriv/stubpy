"""A public alias that ``drawlib.standby`` defines differently under the same name."""
from __future__ import annotations

Seconds = float | int


def linger(*, delay: Seconds = 0.0) -> None:
    """Annotated with this module's ``Seconds``."""
