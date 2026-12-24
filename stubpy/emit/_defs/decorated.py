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

from ..decorators import stub_decorator
from ..typetext import TYPEVARS, Binder, MemberKind, bind_written_name, name_imports, written_type

_TYPEVAR_KINDS = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple"})


def decorated_return(info: FunctionInfo | None, ctx: StubContext, *, method: bool) -> str | None:
    """The return type the one applied decorator of *info* gives it, bound in the stub; ``None`` when it has none
    the decorator's annotations settle (no such decorator, a factory call, parameters it changes, a return type
    variable the receiver does not solve).

    Examples
    --------
    >>> decorated_return(None, StubContext(), method=True) is None
    True
    """
    from stubpy.resolve.static import FuncRef

    from .._source.static import names_in, resolver_of

    module, index = ctx.source_module, ctx.source_index
    applied = [d for d in (info.decorators if info is not None else []) if stub_decorator(d) is None]
    if module is None or index is None or len(applied) != 1 or "(" in applied[0]:
        return None
    ref = resolver_of(index).names.expression(module, applied[0], None)
    if not isinstance(ref, FuncRef) or not ref.info.raw_params:
        return None
    taken = callable_parts(ref.info.raw_arg_annotations.get(ref.info.raw_params[0].name))
    given = callable_parts(ref.info.raw_return_annotation)
    if taken is None or given is None or taken[:2] != given[:2]:
        return None
    prefix, ret = given[0], given[2]
    if method and prefix and ret == prefix[0]:
        return bind_written_name("Self", ctx)
    names = names_in(ret)
    if names is None or set(prefix) & set(names) or any(_type_variable(index, ref.module, n) for n in names):
        return None
    needed = {} if ref.module is module else name_imports(names, ref.module, ctx)
    if needed is None:
        return None
    Binder(ctx).record_imports(needed)
    return written_type(MemberKind.RETURN, ret, ctx) or None


def _type_variable(index: Any, there: Any, name: str, depth: int = 0) -> bool:
    """Whether *name* in module *there* is a type variable: declared there, or imported from where it is
    (``from ._typing import P``); bound, when the module is loaded."""
    if any(d.name == name and d.kind in _TYPEVAR_KINDS for d in there.symbols.typevar_decls):
        return True
    loaded = sys.modules.get(there.name)
    if loaded is not None and isinstance(vars(loaded).get(name), TYPEVARS):
        return True
    imp = next((i for i in there.symbols.imports if i.local == name and i.module and i.name != "*"), None)
    owner = index.import_from(there, imp.module) if imp is not None and depth < 8 else None
    return owner is not None and _type_variable(index, owner, imp.name, depth + 1)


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
