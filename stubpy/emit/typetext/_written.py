"""
Sanctioned binding for text stubpy writes itself rather than renders: typing names, decorators and declarations it
spells, and type text ``render_type`` already rendered that is written again elsewhere.
"""
from __future__ import annotations

from collections.abc import Iterable

from stubpy.state.context import StubContext

from ._binder import Binder
from ._source_names import bind_own_imports


def bind_written_name(text: str, ctx: StubContext | None) -> str:
    """Bind a name, decorator or source expression stubpy writes itself (``overload``, ``ClassVar``,
    ``@dataclass(frozen=True)``) and return *text* unchanged.

    Examples
    --------
    >>> bind_written_name("ClassVar", None)
    'ClassVar'
    """
    return bind_own_imports(text, ctx)


def bind_written_names(names: Iterable[str], ctx: StubContext | None) -> None:
    """Bind each root name in *names* the stub writes itself (``TypeAlias``, ``TypeVar``, ``Required``)."""
    if ctx is not None:
        Binder(ctx).record_written(names)


def rebind(text: str, ctx: StubContext | None) -> str:
    """Re-bind type text ``render_type`` already rendered, where it is written again (a return copied into an
    overload branch, a receiver on a def line) and return it unchanged."""
    return bind_own_imports(text, ctx)
