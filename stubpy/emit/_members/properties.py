"""
Property and cached-property stubs: getter type, setter and deleter.
"""
from __future__ import annotations

import ast
import functools
from typing import Any

from stubpy.emit.typetext import rebind, written_decorator
from stubpy.resolve import signature_of
from stubpy.state.context import StubContext

from ..annotations.source import hint_text
from .ast_attributes import getter_type
from .descriptors import find_property_mro
from .method_lookup import class_info_of


def _setter_signature(fset: Any, ctx: StubContext, getter_type: str = "") -> str:
    """Return ``value: T`` for a property setter; an unannotated value takes the getter's type."""
    sig = signature_of(fset)
    val_params = [p for n, p in sig.parameters.items() if n not in ("self", "cls")] if sig else []
    val_name = val_params[0].name if val_params else "value"
    val_ann_str = hint_text(fset, val_name, ctx) if val_params else ""
    val_ann_str = val_ann_str or getter_type
    return f"{val_name}: {val_ann_str}" if val_ann_str else val_name


def _lambda_getter_type(cls: type, name: str, fget: Any, ctx: StubContext) -> str:
    """The return type of the one method a lambda getter calls (``property(lambda self: self._point("c"))``), or ``""``.

    The lambda's code names the method it reads; when the interpreter does not record that (GraalPy), the class
    source's ``name = property(...)`` is read instead.
    """
    if getattr(fget, "__name__", None) != "<lambda>":
        return ""
    names = getattr(getattr(fget, "__code__", None), "co_names", ())
    if len(names) == 1:
        method = getattr(cls, names[0], None)
        return hint_text(method, "return", ctx) if callable(method) else ""
    info = class_info_of(cls, ctx)
    attr = next((a for a in info.attributes if a.name == name), None) if info is not None else None
    try:
        call = ast.parse(attr.value_repr or "", mode="eval").body if attr is not None else None
    except SyntaxError:
        return ""
    if not isinstance(call, ast.Call) or not call.args or info is None:
        return ""
    return getter_type(call.args[0], info, ctx)


def property_stub(cls: type, method_name: str, raw: property, ctx: StubContext,
                   indent: str, is_abstract: bool, type_ignore: str | None = None) -> str:
    """Emit ``@property`` plus ``@name.setter`` / ``@name.deleter`` found anywhere in the MRO; *type_ignore* is the
    getter's written ``# type: ignore[...]``."""
    complete_prop = find_property_mro(cls, method_name) or raw

    ret_str = hint_text(complete_prop.fget, "return", ctx) if complete_prop.fget is not None else ""
    if not ret_str:
        ret_str = _lambda_getter_type(cls, method_name, complete_prop.fget, ctx)
    ret_part = f" -> {rebind(ret_str, ctx)}" if ret_str else ""

    lines: list[str] = [f"{indent}@{written_decorator('property', ctx)}"]
    if is_abstract:
        lines.append(f"{indent}@{written_decorator('abstractmethod', ctx)}")
    lines.append(f"{indent}def {method_name}(self){ret_part}: ...{f'  {type_ignore}' if type_ignore else ''}")

    if complete_prop.fset is not None:
        lines.append(f"{indent}@{method_name}.setter")
        lines.append(f"{indent}def {method_name}(self, {_setter_signature(complete_prop.fset, ctx, ret_str)}) -> None: ...")
    if complete_prop.fdel is not None:
        lines.append(f"{indent}@{method_name}.deleter")
        lines.append(f"{indent}def {method_name}(self) -> None: ...")
    return "\n".join(lines)


def cached_property_stub(method_name: str, raw: functools.cached_property, ctx: StubContext,
                          indent: str) -> str:
    """Emit ``@cached_property`` with the wrapped function's return type."""
    ret_str = hint_text(raw.func, "return", ctx)
    ret_part = f" -> {rebind(ret_str, ctx)}" if ret_str else ""
    return f"{indent}@{written_decorator('cached_property', ctx)}\n{indent}def {method_name}(self){ret_part}: ..."
