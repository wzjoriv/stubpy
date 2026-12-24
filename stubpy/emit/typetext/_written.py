"""
Sanctioned binding for text stubpy writes itself rather than renders: typing names, decorators and declarations it
spells, and type text ``render_type`` already rendered that is written again elsewhere.
"""
from __future__ import annotations

import builtins
import re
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


def written_decorator(text: str, ctx: StubContext | None, *, bound: bool = False) -> str:
    """Decorator *text* (no ``@``) the stub writes, bound and returned; its name module-qualified when the module
    binds that name to something else (``typing.overload`` beside ``from numba import overload``), or
    ``builtins.property`` in a class with a member named ``property``. A *bound* decorator, one the source writes
    as a bare name (``@cached_property`` beside ``from django.utils.functional import cached_property``), means
    what the module binds and keeps its spelling; only a class member hiding a builtin respells it.

    Examples
    --------
    >>> written_decorator("dataclass(frozen=True)", None)
    'dataclass(frozen=True)'
    """
    name = re.match(r"\w*", text).group()  # type: ignore[union-attr]
    if not name or text[len(name):len(name) + 1] == ".":
        return bind_own_imports(text, ctx)
    binder = Binder(ctx)
    shadowed = binder.bind_shadowed(name) if hasattr(builtins, name) else None
    if shadowed is not None and shadowed.name.startswith("builtins."):
        spelled = binder.record(shadowed) or name  # a class member ``property: Alias`` hides the builtin
    else:
        spelled = name if bound else binder.written_spelling(name)
    return bind_own_imports(spelled + text[len(name):], ctx)


def overload_decorator(ctx: StubContext | None) -> str:
    """The ``@overload`` line (without indent) the stub writes, bound (see :func:`written_decorator`).

    Examples
    --------
    >>> overload_decorator(None)
    '@overload'
    """
    return f"@{written_decorator('overload', ctx)}"


def is_overload_line(line: str) -> bool:
    """True for an ``@overload`` line, bare or module-qualified (``@typing.overload``).

    Examples
    --------
    >>> is_overload_line("    @overload"), is_overload_line("@typing.overload"), is_overload_line("@overloaded")
    (True, True, False)
    """
    text = line.partition("#")[0].strip()
    return text.startswith("@") and text[1:].rpartition(".")[2] == "overload"
