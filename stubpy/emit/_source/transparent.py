"""
The function an identity-typed decorator wrapped, recovered from the wrapper's closure.
"""
from __future__ import annotations

import types
from typing import Any

from stubpy.analysis.harvest.models import FunctionInfo
from stubpy.resolve.static import FuncRef
from stubpy.state.context import StubContext

from .static import resolver_of


def adopt_wrapped(fn: Any, info: FunctionInfo | None, ctx: StubContext) -> None:
    """Point the wrapper *fn* at the ``def`` it wraps (``__wrapped__``, as :func:`functools.wraps` sets) when
    every decorator of *info* is typed ``(func: F) -> F``, so signatures and hints read from the ``def``."""
    if isinstance(fn, types.FunctionType) and "__wrapped__" not in fn.__dict__:
        original = transparent_original(fn, info, ctx)
        if original is not None:
            fn.__wrapped__ = original  # type: ignore[attr-defined]


def transparent_original(fn: Any, info: FunctionInfo | None, ctx: StubContext) -> types.FunctionType | None:
    """The ``def`` *fn* wraps when every source decorator of *info* is typed ``(func: F) -> F``, else ``None``.

    Type checkers then see the ``def`` itself, though at run time the name holds the decorator's wrapper (bokeh's
    ``notify_owner``, which returns ``cast(F, wrapper)`` without ``functools.wraps``): the wrapper's
    ``(self: Container, *args: Any, **kwargs: Any) -> Any`` is not the signature to write.
    """
    if info is None or not info.decorators or not isinstance(fn, types.FunctionType):
        return None
    if fn.__code__.co_name == info.name or not all(_identity_typed(d, ctx) for d in info.decorators):
        return None
    for cell in fn.__closure__ or ():
        try:
            value = cell.cell_contents
        except ValueError:  # an empty cell
            continue
        if isinstance(value, types.FunctionType) and value.__code__.co_name == info.name:
            return value
    return None


def _identity_typed(decorator: str, ctx: StubContext) -> bool:
    """True when *decorator* names a source function whose one parameter and return are the same type variable."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or "(" in decorator:
        return False
    ref = resolver_of(index).names.dotted(module, decorator)
    if not isinstance(ref, FuncRef):
        return False
    fi = ref.info
    if len(fi.raw_params) != 1 or fi.raw_params[0].kind not in ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD"):
        return False
    var = fi.raw_params[0].annotation_str
    if var is None or fi.raw_return_annotation != var:
        return False
    declared = {p.partition(":")[0].partition("=")[0].strip() for p in fi.type_params}
    declared |= {t.name for t in ref.module.symbols.typevar_decls if t.kind == "TypeVar"}
    return var in declared
