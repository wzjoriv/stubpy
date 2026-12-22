"""
Types an untyped method override takes from the first method up the MRO that has one.
"""
from __future__ import annotations

import ast
import inspect
import textwrap
import typing
from collections.abc import Callable, Iterator
from typing import Any

from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo
from stubpy.resolve import hints_of, signature_of, unwrap_callable, unwrap_descriptor
from stubpy.resolve.static import ClassRef, SourceModule, generic_params, method_ref, static_mro
from stubpy.state.context import StubContext

from ..annotations.params import documented_type, is_plain_annotation, literal_strings, raw_key
from ..annotations.source import raw_text, signature_text
from ..typetext import Binder, MemberKind, TypeText, name_bindings, respelled, staged
from .inferred import documented_types

_NOT_INHERITED = frozenset({"__init__", "__new__"})
_VARIABLE_KINDS = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple"})
_EMPTY = (inspect.Parameter.empty, inspect.Signature.empty, None)

Lookup = Callable[[inspect.Parameter | None], "TypeText | None"]


class Inherited:
    """Lazy lookups of the types the bases give one method; *find(param)* (``None`` for the return)."""

    def __init__(self, find: Lookup) -> None:
        self._find = find

    def param(self, param: inspect.Parameter) -> TypeText | None:
        """The type of the base parameter matching *param* by name and kind, or ``None``."""
        return self._find(param)

    def returns(self) -> TypeText | None:
        """The return type of the first base method that has one, or ``None``."""
        return self._find(None)


def _applies(name: str, ctx: StubContext) -> bool:
    return bool(getattr(ctx.config, "types_from_base", True)) and name not in _NOT_INHERITED


def _rendered(kind: MemberKind, ctx: StubContext, render: Callable[[], str]) -> TypeText | None:
    """*render*'s text staged; ``None`` (nothing recorded) when it gives no usable type."""
    with staged(ctx) as stage:
        text = render()
    return stage.result(text) if text and text != "Incomplete" else None


def _is_variable(obj: Any) -> bool:
    return type(obj).__name__ in _VARIABLE_KINDS


def live_inherited(cls: type, name: str, ctx: StubContext) -> Inherited | None:
    """The inherited types of method *name* of the live *cls*; ``None`` when the option is off or it is exempt.

    Examples
    --------
    >>> class A:
    ...     def f(self, x: int) -> str: ...
    >>> class B(A):
    ...     def f(self, x): ...
    >>> live_inherited(B, "f", StubContext()).returns().text
    'str'
    """
    if not _applies(name, ctx):
        return None

    def find(param: inspect.Parameter | None) -> TypeText | None:
        for base, fn in _live_bases(cls, name):
            if _overloaded(base, fn):
                return None
            sig = signature_of(fn)
            if sig is None:
                continue
            if param is None:
                runtime, key = sig.return_annotation, "return"
            else:
                match = sig.parameters.get(param.name)
                if match is None or match.kind != param.kind:
                    continue
                runtime, key = match.annotation, raw_key(match)
            runtime = hints_of(fn).get(key.lstrip("*"), runtime)
            text = raw_text(fn, key)
            if runtime in _EMPTY and not text:
                found = _live_documented(fn, param, ctx)
                if found is not None:
                    return found
                continue
            return _live_typed(cls, base, fn, text, runtime, param, ctx)
        return None

    return Inherited(find)


def _live_bases(cls: type, name: str) -> Iterator[tuple[type, Any]]:
    for base in getattr(cls, "__mro__", ())[1:]:
        if base.__module__ == "builtins" or name not in vars(base):
            continue
        fn = unwrap_callable(unwrap_descriptor(vars(base)[name]))
        if inspect.isfunction(fn):
            yield base, fn


def _overloaded(base: type, fn: Any) -> bool:
    """Whether *base* declares ``@overload`` variants of *fn*: from the overload registry (Python 3.11+), else
    from *base*'s source."""
    get_overloads = getattr(typing, "get_overloads", None)
    if get_overloads is not None:
        return bool(get_overloads(fn))
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(base)))
    except (OSError, TypeError, SyntaxError):
        return False
    body = tree.body[0].body if tree.body and isinstance(tree.body[0], ast.ClassDef) else []
    return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn.__name__
               and any(_is_overload(d) for d in node.decorator_list) for node in body)


def _is_overload(decorator: ast.expr) -> bool:
    return (isinstance(decorator, ast.Name) and decorator.id == "overload") or (
        isinstance(decorator, ast.Attribute) and decorator.attr == "overload")


def _live_documented(fn: Any, param: inspect.Parameter | None, ctx: StubContext) -> TypeText | None:
    documented = documented_types(fn, None, ctx, report=False)
    text = documented.returns if param is None else documented.params.get(param.name)
    if not text or (getattr(fn, "__globals__", None) is not ctx.module_namespace and not is_plain_annotation(text)):
        return None
    return documented_type(literal_strings(text), ctx)


def _live_typed(cls: type, base: type, fn: Any, text: str | None, runtime: Any, param: inspect.Parameter | None,
                ctx: StubContext) -> TypeText | None:
    kind = MemberKind.RETURN if param is None else MemberKind.PARAM
    home = getattr(fn, "__globals__", None)
    if isinstance(runtime, str) or runtime in _EMPTY:
        names = _names(text or runtime or "")
        if names is None or any(_is_variable((home or {}).get(n)) for n in names):
            return None
    elif _is_variable(runtime):
        arg = _live_argument(cls, base, runtime)
        return None if arg is None else _rendered(kind, ctx, lambda: signature_text(kind, None, None, ctx, runtime=arg))
    elif getattr(runtime, "__parameters__", ()):
        return None
    return _rendered(kind, ctx, lambda: signature_text(kind, text, home, ctx, runtime=runtime, owner=fn))


def _live_argument(cls: type, base: type, var: Any) -> Any:
    """The concrete argument *cls* gives *base*'s type parameter *var* in a direct ``Base[int]`` base, else ``None``."""
    params = getattr(base, "__parameters__", ())
    if var not in params or any(type(p).__name__ != "TypeVar" for p in params):
        return None
    for alias in getattr(cls, "__orig_bases__", ()):
        args = typing.get_args(alias)
        if typing.get_origin(alias) is not base or len(args) != len(params):
            continue
        arg = args[params.index(var)]
        if arg is Ellipsis or _is_variable(arg) or getattr(arg, "__parameters__", ()):
            return None
        return arg
    return None


def static_inherited(minfo: FunctionInfo, owner: ClassInfo | None, ctx: StubContext) -> Inherited | None:
    """The inherited types of method *minfo* of the source class *owner* in no-import mode, from the bases the
    source index resolves (bases outside the package are skipped); ``None`` when not applicable."""
    module, index = ctx.source_module, ctx.source_index
    if owner is None or module is None or index is None or ctx.module_namespace or not _applies(minfo.name, ctx):
        return None
    from .._source.static import resolver_of

    resolver = resolver_of(index).names
    cref = ClassRef(module, owner)
    bases = []
    for klass in static_mro(resolver, cref)[1:]:
        found = method_ref(klass, minfo.name) if isinstance(klass, ClassRef) else None
        if found is not None:
            bases.append((klass, found.info, bool(found.overloads)))

    def find(param: inspect.Parameter | None) -> TypeText | None:
        for klass, info, overloaded in bases:
            if overloaded:
                return None
            if param is None:
                text = info.raw_return_annotation
            else:
                match = next((rp for rp in info.raw_params if rp.name == param.name), None)
                if match is None or match.kind != param.kind.name:
                    continue
                text = match.annotation_str
            if not text:
                found = _static_documented(klass.module, info, param, ctx)
                if found is not None:
                    return found
                continue
            return _static_typed(resolver, cref, klass, info, text, param, ctx)
        return None

    return Inherited(find)


def _static_documented(there: SourceModule, info: FunctionInfo, param: inspect.Parameter | None,
                       ctx: StubContext) -> TypeText | None:
    documented = documented_types(None, info, ctx, report=False)
    text = documented.returns if param is None else documented.params.get(param.name)
    if not text or (there is not ctx.source_module and not is_plain_annotation(text)):
        return None
    return documented_type(literal_strings(text), ctx)


def _variables(module: SourceModule, *extra: list[str]) -> set[str]:
    names = {tv.name for tv in module.symbols.typevar_decls if tv.kind in _VARIABLE_KINDS}
    return names | {p.split(":")[0].split("=")[0].strip().lstrip("*") for group in extra for p in group}


def _static_typed(resolver: Any, cref: ClassRef, klass: ClassRef, info: FunctionInfo, text: str,
                  param: inspect.Parameter | None, ctx: StubContext) -> TypeText | None:
    kind = MemberKind.RETURN if param is None else MemberKind.PARAM
    names = _names(text)
    if names is None:
        return None
    if set(names) & _variables(klass.module, klass.info.type_params, info.type_params):
        arg = _static_argument(resolver, cref, klass, text.strip())
        return None if arg is None else _rendered(kind, ctx, lambda: signature_text(kind, arg, None, ctx))
    there = klass.module

    def render() -> str:
        spelled = text
        if there is not ctx.source_module:
            found = name_bindings(names, there, ctx)
            if found is None:
                return ""
            binder = Binder(ctx)
            for binding in found.values():
                binder.record(binding)
            spelled = respelled(text, found)
        return signature_text(kind, spelled, None, ctx)

    return _rendered(kind, ctx, render)


def _static_argument(resolver: Any, cref: ClassRef, klass: ClassRef, var: str) -> str | None:
    """The concrete argument text *cref* gives *klass*'s plain ``TypeVar`` *var* in a direct ``Base[int]`` base."""
    plain = {tv.name for tv in klass.module.symbols.typevar_decls if tv.kind == "TypeVar"}
    plain |= {p.split(":")[0].split("=")[0].strip() for p in klass.info.type_params if not p.startswith("*")}
    params = _declared(klass)
    if var not in params or not set(params) <= plain:
        return None
    own = _variables(cref.module, cref.info.type_params)
    for base in cref.info.bases:
        try:
            node = ast.parse(base, mode="eval").body
        except SyntaxError:
            continue
        target = resolver.dotted(cref.module, ast.unparse(node.value)) if isinstance(node, ast.Subscript) else None
        if getattr(target, "key", None) != klass.key:
            continue
        args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        if len(args) != len(params):
            return None
        arg = ast.unparse(args[params.index(var)])
        names = _names(arg)
        if names is None or "..." in arg or set(names) & own:
            return None
        return arg
    return None


def _declared(klass: ClassRef) -> list[str]:
    return generic_params(klass)


def _names(text: str) -> list[str] | None:
    from .._source.static import names_in

    return names_in(text) if text else []
