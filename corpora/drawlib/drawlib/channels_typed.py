"""Members declared only for type checkers in a class body (svgwriter's color channels)."""
from __future__ import annotations

from dataclasses import Field
from typing import TYPE_CHECKING, Any, ClassVar


class Channels:
    if TYPE_CHECKING:
        __dataclass_fields__: ClassVar[dict[str, Field[Any]]]
        depth: int
        gamma = 2.2

        def checked(self) -> bool: ...

        class Range:
            low: int

        def span(self) -> Channels.Range: ...

    def count(self) -> int:
        return 3
