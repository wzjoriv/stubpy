"""
``TypeText`` values and staging: producing text never leaves imports behind unless the text is accepted.
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import MappingProxyType

from stubpy.state.context import StubContext

from ._binder import OUTER_IMPORTS, STAGE_LOG, Binder, Binding


@dataclass(frozen=True)
class TypeText:
    """A type expression for a stub and the imports (``{bound_name: statement}``) its names need.

    ``replay``, when set, is the ordered record of each import as it was made (root, binding, overwrite);
    accepting replays it so ``overwrite=False`` choices are made against the receiving stub, not the stage.
    """

    text: str
    imports: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    replay: tuple[tuple[str, Binding, bool], ...] = ()


class Staged:
    """The imports recorded while a :func:`staged` block ran, and the ``Binding`` behind each."""

    imports: dict[str, str]
    bindings: dict[str, Binding]

    log: list[tuple[str, Binding, bool]]

    def __init__(self) -> None:
        self.imports = {}
        self.bindings = {}
        self.log = []

    def result(self, text: str) -> TypeText:
        """*text* with the imports recorded here, replayable in order."""
        return TypeText(text, MappingProxyType(dict(self.imports)), tuple(self.log))


@contextmanager
def staged(ctx: StubContext) -> Iterator[Staged]:
    """Run a block with a fresh ``ctx.extra_imports`` and ``ctx.bindings``; what it records lands in the yielded
    ``Staged``, not in *ctx*.

    Examples
    --------
    >>> from stubpy.state.context import StubContext
    >>> ctx = StubContext()
    >>> with staged(ctx) as s:
    ...     ctx.extra_imports["Any"] = "from typing import Any"
    >>> s.imports, ctx.extra_imports
    ({'Any': 'from typing import Any'}, {})
    """
    saved = ctx.extra_imports, ctx.bindings
    result = Staged()
    ctx.extra_imports, ctx.bindings = result.imports, result.bindings
    token = STAGE_LOG.set((ctx, result.log))
    outer = OUTER_IMPORTS.set((*OUTER_IMPORTS.get(), (ctx, saved[0])))
    try:
        yield result
    finally:
        OUTER_IMPORTS.reset(outer)
        STAGE_LOG.reset(token)
        ctx.extra_imports, ctx.bindings = saved


def accept(result: TypeText | None, ctx: StubContext) -> str | None:
    """Record *result*'s imports in *ctx* and return its text; ``None`` passes through."""
    if result is None:
        return None
    binder = Binder(ctx)
    if result.replay:
        for root, binding, overwrite in result.replay:
            binder._keep(root, binding, overwrite)
    else:
        binder.record_imports(result.imports)
    return result.text
