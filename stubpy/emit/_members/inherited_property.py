"""
A setter or deleter declared as ``@Base.name.setter`` in a subclass: the inherited getter is written too.
"""
from __future__ import annotations

import dataclasses
import re
import sys

from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo
from stubpy.resolve.static import FuncRef
from stubpy.state.context import StubContext

from .._source.static import bind_names, names_in, resolver_of
from ..annotations.source import signature_text
from ..typetext import MemberKind, written_decorator, written_type

_ACCESSOR_RE = re.compile(r"^([\w.]+)\.(\w+)\.(setter|deleter)$")


def inherited_accessor(minfo: FunctionInfo, ci: ClassInfo, ctx: StubContext,
                       indent: str) -> tuple[list[str], FunctionInfo] | None:
    """Return the getter lines and *minfo* rewritten to ``@name.setter`` when it extends a base class property."""
    for i, dec in enumerate(minfo.decorators):
        match = _ACCESSOR_RE.match(dec)
        if match is None or match.group(2) != minfo.name:
            continue
        if any(m.name == minfo.name and "property" in m.decorators for m in ci.methods):
            return None
        ret = _getter_return(match.group(1), minfo.name, ctx)
        getter = [f"{indent}@{written_decorator('property', ctx)}",
                  f"{indent}def {minfo.name}(self){f' -> {ret}' if ret else ''}: ..."]
        decorators = list(minfo.decorators)
        decorators[i] = f"{minfo.name}.{match.group(3)}"
        return getter, dataclasses.replace(minfo, decorators=decorators)
    return None


def _getter_return(owner: str, name: str, ctx: StubContext) -> str:
    """Return the annotated return of ``owner.name``'s getter: see
    :func:`~stubpy.emit.annotations.source.signature_text`; without its live module, the source text only when
    its names can be written here."""
    if ctx.source_module is None or ctx.source_index is None:
        return ""
    ref = resolver_of(ctx.source_index).names.dotted(ctx.source_module, f"{owner}.{name}")
    if not isinstance(ref, FuncRef) or not ref.info.raw_return_annotation:
        return ""
    text = ref.info.raw_return_annotation
    home = ctx.module_namespace if ref.module is ctx.source_module else getattr(sys.modules.get(ref.module.name), "__dict__", None)
    if home and ctx.module_namespace:
        return signature_text(MemberKind.RETURN, text, home, ctx)
    names = names_in(text)
    if names is None or (ref.module is not ctx.source_module and not bind_names(names, ref.module, ctx)):
        return ""
    return written_type(MemberKind.RETURN, text, ctx)
