"""
The return type a typed decorator gives the function it wraps, when the decorator keeps the parameters: ``(f:
Callable[Concatenate[S, P], X]) -> Callable[Concatenate[S, P], R]`` makes ``def orbit(self) -> None`` return
``R``, ``Self`` when ``R`` is the receiver's type variable.
"""
from __future__ import annotations

import ast
import sys
from typing import Any

from stubpy.analysis.harvest.models import FunctionInfo
from stubpy.state.context import StubContext

from .._source.static import names_in, resolver_of
from ..decorators import stub_decorator
from ..typetext import TYPEVARS, Binder, MemberKind, bind_written_name, name_imports, written_type

_TYPEVAR_KINDS = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple"})


def decorated_return(info: FunctionInfo | None, ctx: StubContext, *, method: bool) -> str | None:
    """The return type the applied decorators of *info* give it, bound in the stub; ``None`` when they settle none
    (no such decorator, a factory call, parameters one changes, a return type variable the receiver does not
    solve). A decorator that keeps the signature (``Callable[P, R] -> Callable[P, R]``) passes on the return type
    the one beneath it gives.

    Examples
    --------
    >>> decorated_return(None, StubContext(), method=True) is None
    True
    """
    module, index = ctx.source_module, ctx.source_index
    applied = [d for d in (info.decorators if info is not None else []) if stub_decorator(d) is None]
    if module is None or index is None or not applied:
        return None
    given = None
    for decorator in reversed(applied):  # innermost first
        effect = _effect(decorator, ctx, method=method)
        if effect is None:
            return None
        if effect is not _KEEPS:
            given = effect
    if given is None:
        return None
    ret, there = given
    if there is None:
        return bind_written_name("Self", ctx)
    needed = {} if there is module else name_imports(names_in(ret) or [], there, ctx)
    if needed is None:
        return None
    Binder(ctx).record_imports(needed)
    return written_type(MemberKind.RETURN, ret, ctx) or None


_KEEPS: tuple[str, Any] = ("", None)


def _effect(decorator: str, ctx: StubContext, *, method: bool) -> tuple[str, Any] | None:
    """What *decorator* does to the return type: ``(return, module)`` when it sets one (module ``None`` for the
    receiver, ``Self``), ``_KEEPS`` when it keeps the signature, ``None`` when its annotations do not settle it."""
    from stubpy.resolve.static import FuncRef

    module, index = ctx.source_module, ctx.source_index
    if "(" in decorator:
        return None
    ref = resolver_of(index).names.expression(module, decorator, None)
    if not isinstance(ref, FuncRef) or not ref.info.raw_params:
        return None
    taken = callable_parts(ref.info.raw_arg_annotations.get(ref.info.raw_params[0].name))
    given = callable_parts(ref.info.raw_return_annotation)
    if taken is None or given is None or taken[:2] != given[:2]:
        return None
    prefix, ret = given[0], given[2]
    if ret == taken[2] and ret not in prefix and type_variable(index, ref.module, ret):
        return _KEEPS
    if method and prefix and ret == prefix[0]:
        return "Self", None
    names = names_in(ret)
    if names is None or set(prefix) & set(names) or any(type_variable(index, ref.module, n) for n in names):
        return None
    return ret, ref.module


def type_variable(index: Any, there: Any, name: str, depth: int = 0) -> bool:
    """Whether *name* in module *there* is a type variable: declared there, or imported from where it is
    (``from ._typing import P``); bound, when the module is loaded."""
    if any(d.name == name and d.kind in _TYPEVAR_KINDS for d in there.symbols.typevar_decls):
        return True
    loaded = sys.modules.get(there.name)
    if loaded is not None and isinstance(vars(loaded).get(name), TYPEVARS):
        return True
    imp = next((i for i in there.symbols.imports if i.local == name and i.module and i.name != "*"), None)
    owner = index.import_from(there, imp.module) if imp is not None and depth < 8 else None
    return owner is not None and type_variable(index, owner, imp.name, depth + 1)


def callable_alias(index: Any, there: Any, name: str, depth: int = 0) -> bool:
    """Whether *name* in module *there* is a type alias of a ``Callable[...]`` naming no type variable (``Effect =
    Callable[..., None]``), declared there or imported from where it is."""
    decl = next((d for d in there.symbols.typevar_decls if d.name == name and d.kind == "TypeAlias"), None)
    if decl is not None:
        try:
            node = ast.parse(decl.source_str or "", mode="eval").body
        except SyntaxError:
            return False
        names = names_in(decl.source_str) or []
        return (isinstance(node, ast.Subscript) and _last(node.value) == "Callable" and bool(names)
                and not any(type_variable(index, there, n) for n in names))
    imp = next((i for i in there.symbols.imports if i.local == name and i.module and i.name != "*"), None)
    owner = index.import_from(there, imp.module) if imp is not None and depth < 8 else None
    return owner is not None and callable_alias(index, owner, imp.name, depth + 1)


def applied_return(decorator: str, ctx: StubContext) -> tuple[str, Any] | None:
    """``(return, module)`` a plain ``@name`` decorator annotates for the function it takes: a function's, or the
    ``__call__`` of an instance's class (an alias of a method too); of the variant (overload) that takes the
    function alone. ``None`` for a factory call, or when no variant is annotated so."""
    from stubpy.resolve.static import FuncRef, InstanceRef

    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or "(" in decorator:
        return None
    resolver = resolver_of(index).names
    ref = resolver.expression(module, decorator, None)
    receiver = 0
    if isinstance(ref, InstanceRef):
        receiver = 1
        alias = next((a.value_repr for a in ref.cls.info.attributes if a.name == "__call__"
                      and a.annotation_str is None and (a.value_repr or "").isidentifier()), None)
        ref = resolver.inherited_method(ref.cls, "__call__") or (
            resolver.inherited_method(ref.cls, alias) if alias else None)
    if not isinstance(ref, FuncRef):
        return None
    for variant in ref.overloads or [ref.info]:
        params = variant.raw_params[receiver:]
        if params and variant.raw_return_annotation and _takes_one(params):
            return variant.raw_return_annotation, ref.module
    return None


def _takes_one(params: list[Any]) -> bool:
    positional = [p for p in params if p.kind in ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD")]
    return (bool(positional) and positional[0] is params[0] and params[0].default_repr is None
            and all(p.default_repr is not None or p.kind.startswith("VAR_") for p in params[1:]))


def kept_decorator(info: FunctionInfo | None, ctx: StubContext) -> str | None:
    """The outermost decorator of *info* the stub keeps on the def, as a type checker solves its return from the
    def's signature: an instance's ``__call__``, or a function, returning a generic class or alias in a type
    variable of the def (``EffectFunction[P]``), which no written type can spell for keyword-only parameters.

    Examples
    --------
    >>> kept_decorator(None, StubContext()) is None
    True
    """
    from stubpy.resolve.static import ClassRef, FuncRef

    if info is None or not info.decorators or stub_decorator(info.decorators[0]) is not None:
        return None
    decorator = info.decorators[0]
    found = applied_return(decorator, ctx)
    if found is None or any(part.startswith("_") for part in decorator.split(".")):
        return None
    ret, there = found
    index = ctx.source_index
    names = names_in(ret) or []
    if not any(type_variable(index, there, n) for n in names) or type_variable(index, there, ret.strip()):
        return None
    resolver = resolver_of(index).names
    if isinstance(resolver.expression(ctx.source_module, decorator, None), FuncRef):
        head = ret.partition("[")[0].strip()
        if not isinstance(resolver.expression(there, head, None), ClassRef):
            return None
    return bind_written_name(decorator, ctx)


def callable_parts(text: str | None) -> tuple[tuple[str, ...], str, str] | None:
    """``(prefix, paramspec, return)`` of ``Callable[Concatenate[A, P], R]`` or ``Callable[P, R]``, else ``None``.

    Examples
    --------
    >>> callable_parts("Callable[Concatenate[S, P], S]"), callable_parts("typing.Callable[P, int]")
    ((('S',), 'P', 'S'), ((), 'P', 'int'))
    >>> callable_parts("Callable[[int], str]") is None
    True
    """
    try:
        node = ast.parse((text or "").strip(), mode="eval").body
    except SyntaxError:
        return None
    if not isinstance(node, ast.Subscript) or _last(node.value) != "Callable":
        return None
    args = node.slice.elts if isinstance(node.slice, ast.Tuple) else []
    if len(args) != 2:
        return None
    params, ret = args
    prefix: tuple[str, ...] = ()
    if isinstance(params, ast.Subscript) and _last(params.value) == "Concatenate":
        inner = params.slice.elts if isinstance(params.slice, ast.Tuple) else [params.slice]
        prefix, params = tuple(ast.unparse(a) for a in inner[:-1]), inner[-1]
    if not isinstance(params, ast.Name):
        return None
    return prefix, params.id, ast.unparse(ret)


def _last(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None
