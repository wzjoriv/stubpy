"""
``TypeText`` values and staging: producing text never leaves imports behind unless the text is accepted.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import MappingProxyType

from stubpy.state.context import StubContext

from ._binder import Binder


@dataclass(frozen=True)
class TypeText:
    """A type expression for a stub and the imports (``{bound_name: statement}``) its names need."""

    text: str
    imports: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))


class Staged:
    """The imports recorded while a :func:`staged` block ran."""

    imports: dict[str, str]

    def __init__(self) -> None:
        self.imports = {}


@contextmanager
def staged(ctx: StubContext) -> Iterator[Staged]:
    """Run a block with a fresh ``ctx.extra_imports``; its imports land in the yielded ``Staged``, not in *ctx*.

    Examples
    --------
    >>> from stubpy.state.context import StubContext
    >>> ctx = StubContext()
    >>> with staged(ctx) as s:
    ...     ctx.extra_imports["Any"] = "from typing import Any"
    >>> s.imports, ctx.extra_imports
    ({'Any': 'from typing import Any'}, {})
    """
    saved = ctx.extra_imports
    result = Staged()
    ctx.extra_imports = result.imports
    try:
        yield result
    finally:
        ctx.extra_imports = saved


def accept(result: TypeText | None, ctx: StubContext) -> str | None:
    """Record *result*'s imports in *ctx* and return its text; ``None`` passes through."""
    if result is None:
        return None
    Binder(ctx).record_imports(result.imports)
    return result.text
