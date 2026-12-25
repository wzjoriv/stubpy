"""
Source back-tracing: resolve variadics from source and import the names foreign parameters use.
"""
from __future__ import annotations

import ast
import inspect
import re

from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo, NonLiteralDefault
from stubpy.emit.typetext import Binder
from stubpy.resolve import ParamWithHints
from stubpy.resolve.static import (
    ClassRef,
    FuncRef,
    PartialRef,
    SourceHints,
    SourceIndex,
    SourceModule,
    StaticResolver,
)
from stubpy.state.context import StubContext

from ..typetext import name_bindings, name_imports, respelled

_ELLIPSIS = NonLiteralDefault("...")


def static_params(
    info: FunctionInfo, ctx: StubContext, owner: ClassInfo | None = None, *, live: bool = False,
) -> list[ParamWithHints] | None:
    """Return *info*'s parameters with ``*args`` / ``**kwargs`` resolved from source, or ``None`` when not applicable.

    Applies when the function forwards a variadic and the module was not
    imported, or with *live* when runtime back-tracing left one open.
    """
    module = ctx.source_module
    index = ctx.source_index
    if module is None or index is None or (ctx.module_namespace and not live) or not (
        ctx.config.forward_kwargs and ctx.config.forward_args
    ):
        return None
    if not any(p.kind in ("VAR_POSITIONAL", "VAR_KEYWORD") for p in info.raw_params):
        return None
    resolver = resolver_of(index)
    if owner is None:
        params = resolver.function(FuncRef(module, info))
    else:
        cref = ClassRef(module, owner)
        if info.is_overload or not any(m is info for m in owner.methods):
            return None
        params = resolver.method(cref, info.name)
    if params is None:
        return None
    return [bind_foreign(p, h, ctx) for p, h in params]


def _open_variadics(params: list[ParamWithHints]) -> int:
    return sum(p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) for p, _ in params)


def refine_live(
    params: list[ParamWithHints], info: FunctionInfo | None, ctx: StubContext, owner: ClassInfo | None = None,
) -> list[ParamWithHints]:
    """Return *params* from runtime back-tracing, or the source's when they say more.

    The source wins when the live callable is an opaque ``(*args, **kwargs)``
    wrapper of a ``def`` without variadics, and when source back-tracing
    closes more variadics than runtime back-tracing did.
    """
    open_live = _open_variadics(params)
    if info is None or not open_live:
        return params
    if open_live == len(params) and info.raw_params and not info.is_overload and not any(
        rp.kind in ("VAR_POSITIONAL", "VAR_KEYWORD") for rp in info.raw_params
    ):
        from .._defs.ast_params import params_from_raw
        return params_from_raw(info.raw_params, skip_receiver_names=owner is not None)
    try:
        static = static_params(info, ctx, owner, live=True)
    except Exception:
        return params
    if static is None or _open_variadics(static) >= open_live:
        return params
    return static


def resolver_of(index: SourceIndex) -> StaticResolver:
    if index.resolver is None:
        index.resolver = StaticResolver(index)
    return index.resolver


def static_partial(value_repr: str, ctx: StubContext) -> tuple[list[ParamWithHints], str] | None:
    """Return the open parameters and return type of ``partial(target, ...)`` resolved from source."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or ctx.module_namespace:
        return None
    resolver = resolver_of(index)
    ref = resolver.names.expression(module, value_repr, None)
    if not isinstance(ref, PartialRef):
        return None
    params = resolver.of_ref(ref, frozenset())
    if params is None:
        return None
    target = ref.target
    ret = ""
    if isinstance(target, ClassRef):
        ret = target.info.name if bind_names([target.info.name], target.module, ctx) else ""
    elif isinstance(target, FuncRef) and target.info.raw_return_annotation:
        names = names_in(target.info.raw_return_annotation)
        if names is not None and (target.module is module or bind_names(names, target.module, ctx)):
            ret = target.info.raw_return_annotation
    if ref.typevars:  # a bound method of an instance whose class binds the type variables (Registry[Format])
        ret = _substitute(ret, ref.typevars)
        params = [(p.replace(annotation=_substitute(p.annotation, ref.typevars))
                   if isinstance(p.annotation, str) else p, h) for p, h in params]
    return [bind_foreign(p, h, ctx) for p, h in params], ret


def _substitute(text: str, mapping: dict[str, str]) -> str:
    """*text* with each whole-word name in *mapping* replaced by its value."""
    if not text or not mapping:
        return text
    pattern = re.compile(r"\b(" + "|".join(re.escape(k) for k in mapping) + r")\b")
    return pattern.sub(lambda m: mapping[m.group(1)], text)


def names_in(text: str) -> list[str] | None:
    """Return the names an expression uses, or ``None`` when it does not parse."""
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return None
    literals = {
        id(c) for n in ast.walk(tree)
        if isinstance(n, ast.Subscript) and ast.unparse(n.value).rpartition(".")[2] == "Literal"
        for c in ast.walk(n.slice)
    }
    names = [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)]
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in literals:
            inner = names_in(node.value)
            if inner is None:
                return None
            names += inner
    return names


def bind_names(names: list[str], there: SourceModule, ctx: StubContext, *, listed: bool = False) -> bool:
    """Record the imports *names* need in the caller's stub; ``False`` (and nothing recorded) when one cannot be bound.

    With *listed*, a name defined in *there* binds only when its ``__all__`` lists it.
    """
    needed = name_imports(names, there, ctx, listed=listed)
    if needed is None:
        return False
    Binder(ctx).record_imports(needed)
    return True


def bound_text(text: str, there: SourceModule, ctx: StubContext) -> str | None:
    """*text*, written in *there*, spelled as it binds in the caller's stub with its imports recorded, else ``None``."""
    names = names_in(text)
    found = name_bindings(names, there, ctx) if names is not None else None
    if found is None:
        return None
    binder = Binder(ctx)
    found = {name: binder.unshadowed(binding) for name, binding in found.items()}
    for binding in found.values():
        binder.record(binding)
    return respelled(text, found)


def bind_foreign(p: inspect.Parameter, h: dict, ctx: StubContext) -> ParamWithHints:
    """Make a parameter written in another module valid in this stub: import its names or drop them."""
    there = h.module if isinstance(h, SourceHints) else None
    if there is None or there is ctx.source_module:
        return p, h
    if isinstance(p.annotation, str):
        text = bound_text(p.annotation, there, ctx)
        p = p.replace(annotation=inspect.Parameter.empty if text is None else text)
    if isinstance(p.default, NonLiteralDefault) and repr(p.default) != "...":
        names = names_in(repr(p.default))
        if names is None or not bind_names(names, there, ctx, listed=True):
            p = p.replace(default=_ELLIPSIS)
    return p, h
