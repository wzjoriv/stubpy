"""
Classes a :pep:`681` ``dataclass_transform`` makes dataclass-like: through their metaclass, a base class or a
decorator function. Their annotated attributes are fields, whose defaults the stub keeps (``= ...``).
"""
from __future__ import annotations

from typing import Any

from stubpy.analysis.harvest.models import ClassInfo
from stubpy.resolve.static import ClassRef, FuncRef, static_mro
from stubpy.state.context import StubContext

from .._source.static import resolver_of
from ..decorators import decorator_base_name


def transformed(cls: type | None, info: ClassInfo | None, ctx: StubContext) -> bool:
    """True when a ``dataclass_transform`` applies to the class: its metaclass, a base class (not the class
    itself) or one of its decorators is marked.

    Examples
    --------
    >>> transformed(int, None, StubContext())
    False
    """
    if isinstance(cls, type) and any("__dataclass_transform__" in vars(k)
                                     for k in (*cls.__mro__[1:], *type(cls).__mro__)):
        return True
    module, index = ctx.source_module, ctx.source_index
    if info is None or module is None or index is None:
        return False
    resolver = resolver_of(index).names
    for d in info.decorators:
        ref = resolver.expression(module, d.partition("(")[0], None)
        if isinstance(ref, FuncRef) and _marked(ref.info.decorators):
            return True
    for i, klass in enumerate(static_mro(resolver, ClassRef(module, info))):
        if not isinstance(klass, ClassRef):
            continue
        if i and _marked(klass.info.decorators):
            return True
        for base in klass.info.bases:
            if base.startswith("metaclass=") and _marked_class(resolver, klass.module, base.partition("=")[2]):
                return True
    return False


def _marked_class(resolver: Any, module: Any, text: str) -> bool:
    meta = resolver.expression(module, text, None)
    return isinstance(meta, ClassRef) and any(isinstance(k, ClassRef) and _marked(k.info.decorators)
                                              for k in static_mro(resolver, meta))


def _marked(decorators: list[str]) -> bool:
    return any(decorator_base_name(d) == "dataclass_transform" for d in decorators)
