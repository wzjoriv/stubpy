"""
Module-level variable stubs.
"""
from __future__ import annotations

import ast
import builtins
import functools
import inspect
import re
import sys
import types as _builtin_types
from typing import TYPE_CHECKING, Any

from stubpy._constants import MODULE_HOOK_SIGNATURES
from stubpy.analysis.exports import made_here
from stubpy.analysis.harvest.models import FromCall, ImportInfo
from stubpy.analysis.symbols.models import ClassSymbol, FunctionSymbol, OverloadGroup, VariableSymbol
from stubpy.emit.typetext import (
    MISSING,
    TYPEVARS,
    Binder,
    bind_written_name,
    bind_written_names,
    written_type,
)
from stubpy.state.context import StubContext
from stubpy.state.diagnostics import Stage

from ._nameable import nameable_class
from ._presets.assignments import called_value_lines
from .annotations.source import signature_text
from .partials import generate_partial_stub, generate_static_partial_stub, partial_annotation
from .typetext import MemberKind, MemberType, SourceText, accept, evaluated, render_type

if TYPE_CHECKING:
    from stubpy.resolve.static import SourceIndex, SourceModule

_TYPEVAR_KINDS = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple"})


def generate_variable_stub(sym: VariableSymbol, ctx: StubContext) -> str:
    """Generate a ``name: Type`` line for a module-level variable.

    Uses the source annotation, else the inferred type (noted as an INFO
    diagnostic).  ``name = func`` re-binding a function of the module stays
    an assignment; a name bound to a function made at run time (``red = _make("red")``) becomes a ``def``
    from its signature; anything else untyped becomes ``Incomplete``.  A bare ``Final``
    keeps an ``= ...`` initializer, which it needs to be valid. A ``functools.partial``
    becomes a ``def`` with the parameters left open (``partial[T]`` without a
    live module). ``name = helper(target)`` whose *helper* returns a class with a ``__call__`` becomes its
    ``@overload`` variants.

    Parameters
    ----------
    sym : VariableSymbol
        The variable symbol.
    ctx : StubContext
        The current run context.

    Returns
    -------
    str
        The stub line, or ``""``.

    See Also
    --------
    generate_partial_stub : Writes the ``def`` for a partial.

    Examples
    --------
    >>> generate_variable_stub(VariableSymbol("MAX", 1, annotation_str="int"), StubContext())
    'MAX: int'
    """
    if isinstance(sym.live_value, functools.partial):
        return generate_partial_stub(sym.name, sym.live_value, ctx)
    if sym.name in MODULE_HOOK_SIGNATURES and not sym.annotation_str:
        return _module_hook(sym.name, ctx)
    raw = sym.annotation_str or None
    type_str = signature_text(MemberKind.VARIABLE, raw, ctx.module_namespace or None, ctx) or None
    if type_str is not None and type_str.rpartition(".")[2] == "Final":
        made = _final_instance(sym, ctx)
        return f"{sym.name}: {type_str}[{made}]" if made else f"{sym.name}: {type_str} = ..."
    if type_str is None and sym.live_value is None and sym.ast_info is not None:
        partial = partial_annotation(sym.ast_info.value_repr)
        value = sym.ast_info.value_repr or ""
        if partial is not None or _dotted(value):  # ``partial(f, ...)``, or ``get = _REG.get`` (self bound)
            stub = generate_static_partial_stub(sym.name, value, ctx)
            if stub is not None:
                return stub
        type_str = written_type(MemberKind.VARIABLE, partial, ctx) or None

    if type_str is None and sym.ast_info is not None and getattr(sym.ast_info, "call", None) is not None and (
            lines := called_value_lines(sym.name, sym.ast_info.value_repr, ctx)):
        return "\n".join(lines)
    if type_str is None and (alias := _implicit_alias(sym, ctx)) is not None:
        bind_written_names(["TypeAlias"], ctx)
        return f"{sym.name}: TypeAlias = {alias}"
    listed = bool(raw) or sym.name in ctx.requested_names or sym.name in (ctx.all_exports or ())
    if type_str is None and listed and (element := _call_member(sym, ctx)) is not None:
        Binder(ctx).record_imports(element[1])
        type_str = accept(render_type(element[0], ctx, incomplete=True), ctx) or None
    if type_str is None:
        if sym.inferred_type_str and (type_str := written_type(MemberKind.VARIABLE, sym.inferred_type_str, ctx)):
            ctx.diagnostics.info(
                Stage.EMIT,
                sym.name,
                f"Inferred type {type_str!r} for {sym.name!r} from"
                f" {'literal default' if sym.live_value is None else 'runtime value'}.",
            )
        elif listed and (kind := _runtime_type(sym)) is not None:
            type_str = accept(render_type(MemberType(MemberKind.VARIABLE, runtime=kind), ctx, incomplete=True), ctx)
        elif (target := _rebound_name(sym, ctx)) is not None:
            return f"{sym.name} = {bind_written_name(target, ctx)}"
        elif (target := _module_class(sym, ctx)) is not None:
            bind_written_names(["TypeAlias"], ctx)
            return f"{sym.name}: TypeAlias = {_class_value(sym, target, ctx)}"
        elif isinstance(sym.live_value, _builtin_types.FunctionType) and made_here(sym.live_value, ctx.module_name):
            return _live_function(sym, ctx)
        else:
            type_str = "Incomplete"
            Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)

    return f"{sym.name}: {type_str}"


def _final_instance(sym: VariableSymbol, ctx: StubContext) -> str | None:
    """The class of the instance a bare ``Final`` binds (``effect: Final = EFFECTS``, ``EFFECTS = Presets()``),
    written and bound, found from the source; ``None`` otherwise."""
    from stubpy.resolve.static import InstanceRef

    from ._source.static import resolver_of
    from .typetext import name_imports

    value = sym.ast_info.value_repr if sym.ast_info is not None else None
    module, index = ctx.source_module, ctx.source_index
    if not value or module is None or index is None:
        return None
    made = resolver_of(index).names.expression(module, value, None)
    if not isinstance(made, InstanceRef) or made.cls.info not in made.cls.module.symbols.classes:
        return None
    name = made.cls.info.name
    needed = {} if made.cls.module is module else name_imports([name], made.cls.module, ctx)
    if needed is None:
        return None
    Binder(ctx).record_imports(needed)
    return written_type(MemberKind.VARIABLE, name, ctx) or None


def _module_hook(name: str, ctx: StubContext) -> str:
    """``def __getattr__(name: str) -> Any: ...`` / ``def __dir__() -> list[str]: ...``, each builtin named
    ``builtins.X`` where the module binds its name (``def list(...)``, ``class str``)."""
    params, ret = MODULE_HOOK_SIGNATURES[name]
    bound = set(ctx.module_namespace or ())
    if ctx.source_module is not None:
        symbols = ctx.source_module.symbols
        bound |= {d.name for group in (symbols.classes, symbols.functions, symbols.variables) for d in group}
        bound |= {i.local for i in symbols.imports}

    def text(t: str) -> str:
        if t == "Any":
            return bind_written_name("Any", ctx)
        def qualified(m: re.Match[str]) -> str:
            if m[0] in bound and hasattr(builtins, m[0]):
                Binder(ctx).record_import("builtins", "import builtins", overwrite=False)
                return f"builtins.{m[0]}"
            return m[0]
        return re.sub(r"\b[A-Za-z_]\w*\b", qualified, t)

    written = ", ".join(f"{p}: {text(t)}" for p, t in params)
    return f"def {name}({written}) -> {text(ret)}: ..."


def _class_value(sym: VariableSymbol, target: str, ctx: StubContext) -> str:
    """The ``module.Class`` value of *sym*: its source text when it binds, else the live class, else
    ``Incomplete``."""
    home = ctx.module_namespace or None
    runtime = sym.live_value if home is not None and isinstance(sym.live_value, type) else MISSING
    member = MemberType(MemberKind.ALIAS_VALUE, source=SourceText(target, home), runtime=runtime,
                        fallback=SourceText(target))
    return accept(render_type(member, ctx, incomplete=True), ctx) or target


def _implicit_alias(sym: VariableSymbol, ctx: StubContext) -> str | None:
    """The value of an untyped ``Name = A | B`` / ``Name = list[A]`` alias, or ``None``.

    The source text is kept when every name in it binds in the stub; otherwise the runtime value is rendered.
    """
    value = sym.live_value
    if not _parameterized(value):
        return None
    source = sym.ast_info.value_repr if sym.ast_info is not None else None
    home = ctx.module_namespace or None
    member = MemberType(MemberKind.VARIABLE, source=SourceText(source, home) if source else None, runtime=value)
    found = render_type(member, ctx)
    if found is None or not found.text or "<" in found.text:
        return None
    return accept(found, ctx)


def _dotted(value: str) -> bool:
    return "." in value and all(p.isidentifier() for p in value.split("."))


def _parameterized(value: object) -> bool:
    return isinstance(value, (_builtin_types.GenericAlias, _builtin_types.UnionType)) or (
        type(value).__module__ in ("typing", "typing_extensions")
        and all(inspect.getattr_static(value, a, None) is not None for a in ("__origin__", "__args__")))


def omitted_variable(sym: object, ctx: StubContext) -> bool:
    """True when *sym* is a module variable :func:`generate_variable_stub` leaves out: untyped, not asked for, and
    with a value the stub cannot name.

    Examples
    --------
    >>> from stubpy.analysis.harvest.models import VariableInfo
    >>> omitted_variable(VariableSymbol("X", 1, ast_info=VariableInfo("X", 1, value_repr="a | b")), StubContext())
    True
    """
    if not isinstance(sym, VariableSymbol) or sym.annotation_str or sym.inferred_type_str:
        return False
    if sym.name in ctx.requested_names or sym.name in (ctx.all_exports or ()):
        return False
    value = sym.ast_info.value_repr if sym.ast_info is not None else None
    if isinstance(sym.live_value, functools.partial) or _parameterized(sym.live_value) or (
            sym.live_value is None and value and (partial_annotation(value) is not None or _dotted(value))):
        return False
    return _rebound_name(sym, ctx) is None and _module_class(sym, ctx) is None


def _runtime_type(sym: VariableSymbol) -> type | None:
    """The class of a value a call or decorator made, when the stub can name it by its public home."""
    kind = type(sym.live_value)
    if getattr(sym.ast_info, "call", None) is None or sym.live_value is None or kind.__module__ in ("builtins", "types"):
        return None
    return nameable_class(kind)


def decorated_value(sym: FunctionSymbol, ctx: StubContext) -> str | None:
    """The ``name: R`` line for a ``def`` its outermost decorator replaces: ``R`` is a class of the source, or an
    alias of a ``Callable[...]`` without type variables, that a plain ``@decorator`` (a function, or an instance
    by its class's ``__call__``) returns, or the
    ``Callable[[...], R]`` an ``@factory(...)`` returns; ``None`` otherwise. Imported too, as type checkers read the
    decorator's annotation, not the function it wraps.

    Examples
    --------
    >>> decorated_value(FunctionSymbol("main", 1), StubContext()) is None
    True
    """
    from stubpy.resolve.static import ClassRef, InstanceRef

    from ._defs.decorated import callable_alias
    from ._source.static import resolver_of

    info = sym.ast_info
    place = FromCall.of_decorator(info.decorators[0]) if info is not None and info.decorators else None
    if place is None:
        return None
    found = _static_member(place, ctx) or _instance_member(info.decorators[0], ctx)
    member, needed = found if found is not None else (None, {})
    text = member.source.text if member is not None and member.source is not None else None
    if member is None or text is None or ctx.source_index is None or ctx.source_module is None:
        return None
    resolver = resolver_of(ctx.source_index).names
    callee = resolver.expression(ctx.source_module, place.callee, None)
    home = callee.cls.module if isinstance(callee, InstanceRef) else getattr(callee, "module", None)
    if home is None or not (isinstance(resolver.expression(home, text, None), ClassRef)
                            or callable_alias(ctx.source_index, home, text)):
        return None
    Binder(ctx).record_imports(needed)
    written = accept(render_type(member, ctx, incomplete=True), ctx)
    return f"{sym.name}: {written}" if written else None


def _instance_member(decorator: str, ctx: StubContext) -> tuple[MemberType, dict[str, str]] | None:
    """The type an instance's ``__call__`` gives the function a plain ``@instance`` decorates, with the imports
    its text needs; ``None`` for a function decorator, or a return naming a type variable."""
    from stubpy.resolve.static import InstanceRef

    from ._defs.decorated import applied_return, type_variable
    from ._source.static import names_in, resolver_of
    from .typetext import name_imports

    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or "(" in decorator:
        return None
    if not isinstance(resolver_of(index).names.expression(module, decorator, None), InstanceRef):
        return None
    found = applied_return(decorator, ctx)
    names = names_in(found[0]) if found is not None else None
    if found is None or names is None:
        return None
    text, there = found
    if any(type_variable(index, there, n) for n in names):
        return None
    needed = {} if there is module else name_imports(names, there, ctx)
    return (MemberType(MemberKind.VARIABLE, source=SourceText(text)), needed) if needed is not None else None


def _call_member(sym: VariableSymbol, ctx: StubContext) -> tuple[MemberType, dict[str, str]] | None:
    """The type of a name a call or decorator gives, with the imports its text needs: the callee's return
    annotation, or its element for ``a, *b = callee(...)``, written in the callee's module; ``None`` when the
    callee has no annotation, or no ``tuple[...]`` one matching the targets. Under ``@factory(...)`` the factory's
    ``Callable[[...], R]`` gives ``R`` without importing; imported, the runtime value's class is preferred."""
    place = getattr(sym.ast_info, "call", None)
    if not isinstance(place, FromCall):
        return None
    if ctx.module_namespace:
        if place.applied:
            return None
        from .annotations.source import raw_text

        fn = evaluated(place.callee, ctx.module_namespace)
        home = getattr(inspect.unwrap(fn), "__globals__", None) if callable(fn) else None
        text = _element(raw_text(fn, "return"), place) if isinstance(home, dict) else None
        if text is None or _free_typevars(text, home, ctx):
            return None
        value = evaluated(text, home)
        return MemberType(MemberKind.VARIABLE, source=SourceText(text, home), runtime=value), {}
    return _static_member(place, ctx)


def _free_typevars(text: str, home: dict[str, Any], ctx: StubContext) -> bool:
    """Whether return *text*, written in *home*, names a type variable: the call's arguments solve it."""
    from ._source.static import names_in
    from .typetext import harvested_source

    names = set(names_in(text) or ())
    there = harvested_source(sys.modules.get(home.get("__name__", "")), ctx)
    declared = {d.name for d in there.symbols.typevar_decls if d.kind in _TYPEVAR_KINDS} if there is not None else set()
    return bool(names & declared) or any(isinstance(home.get(n), TYPEVARS) for n in names)


def _static_member(place: FromCall, ctx: StubContext) -> tuple[MemberType, dict[str, str]] | None:
    from stubpy.resolve.static import FuncRef

    from ._source.static import names_in, resolver_of
    from .typetext import name_imports

    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None:
        return None
    ref = resolver_of(index).names.expression(module, place.callee, None)
    text = _element(ref.info.raw_return_annotation, place) if isinstance(ref, FuncRef) else None
    if place.applied:
        text = _applied(text)
    names = names_in(text) if text else None
    if not isinstance(ref, FuncRef) or names is None:
        return None
    if {d.name for d in ref.module.symbols.typevar_decls if d.kind in _TYPEVAR_KINDS} & set(names):
        return None
    needed = {} if ref.module is module else name_imports(names, ref.module, ctx)
    if text is None or needed is None:
        return None
    return MemberType(MemberKind.VARIABLE, source=SourceText(text)), needed


def _element(annotation: str | None, place: FromCall) -> str | None:
    """The type *place* takes from the return *annotation*: all of it, its *item* (index or slice), or its element
    of a ``tuple[...]``; a starred target gets ``list[...]``.

    Examples
    --------
    >>> _element("tuple[int, str, bytes]", FromCall("f", 1, 3)), _element("tuple[int, ...]", FromCall("f", 1, 2, 1))
    ('str', 'list[int]')
    >>> _element("tuple[int, str, bytes]", FromCall("f", 1, 2, item=(None, 2, None)))
    'str'
    """
    if place.index is None and place.item is None:
        return annotation or None
    try:
        node: Any = ast.parse(annotation or "", mode="eval").body
    except SyntaxError:
        return None
    if not isinstance(node, ast.Subscript) or ast.unparse(node.value).rpartition(".")[2] not in ("tuple", "Tuple"):
        return None
    elts = [ast.unparse(e) for e in (node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice])]
    variadic = len(elts) == 2 and elts[1] == "..."
    if isinstance(place.item, int):
        if place.index is not None or not (variadic or -len(elts) <= place.item < len(elts)):
            return None
        return elts[0] if variadic else elts[place.item]
    if place.item is not None and not variadic:
        try:
            elts = elts[slice(*place.item)]
        except ValueError:
            return None
    if place.index is None:
        return f"tuple[{elts[0]}, ...]" if variadic else f"tuple[{', '.join(elts) or '()'}]"
    if variadic:
        found = [elts[0]]
    elif place.star is None:
        found = [elts[place.index]] if len(elts) == place.count else []
    elif (extra := len(elts) - place.count + 1) < 0:
        found = []
    elif place.index == place.star:
        found = elts[place.star:place.star + extra]
    else:
        found = [elts[place.index + (extra - 1 if place.index > place.star else 0)]]
    if not found or place.index != place.star:
        return found[0] if found else None
    return f"list[{' | '.join(dict.fromkeys(found))}]"


def _applied(annotation: str | None) -> str | None:
    """The ``R`` of a ``Callable[[...], R]`` *annotation*, or ``None``.

    Examples
    --------
    >>> _applied("Callable[[F], Group]")
    'Group'
    """
    try:
        node: Any = ast.parse(annotation or "", mode="eval").body
    except SyntaxError:
        return None
    if not isinstance(node, ast.Subscript) or ast.unparse(node.value).rpartition(".")[2] != "Callable":
        return None
    parts = node.slice.elts if isinstance(node.slice, ast.Tuple) else []
    return ast.unparse(parts[1]) if len(parts) == 2 else None


def _rebound_name(sym: VariableSymbol, ctx: StubContext) -> str | None:
    """The module function or class a bare ``name = func`` assignment re-binds, or ``None``.

    A builtin class or function the module does not rebind counts too (``ArrowIOError = IOError``), and so does a
    module, class or function the module imports (``sql_dml = _sql_dml`` under ``TYPE_CHECKING``).
    """
    value = sym.ast_info.value_repr if sym.ast_info is not None else None
    if not value or not value.isidentifier() or ctx.symbol_table is None:
        return None
    found = ctx.symbol_table.get(value, hidden=True)
    if isinstance(found, (FunctionSymbol, OverloadGroup, ClassSymbol)):
        return value
    module = ctx.source_module
    imported = next((i for i in reversed(module.symbols.imports) if i.local == value), None) if module else None
    if imported is not None:
        return value if found is None and _names_a_definition(imported, ctx) else None
    builtin = getattr(builtins, value, None)
    if found is not None or not isinstance(builtin, (type, _builtin_types.BuiltinFunctionType)):
        return None
    return value if ctx.module_namespace is None or ctx.module_namespace.get(value, builtin) is builtin else None


_DEFINITIONS = (type, _builtin_types.ModuleType, _builtin_types.FunctionType, _builtin_types.BuiltinFunctionType)


def _names_a_definition(imported: ImportInfo, ctx: StubContext) -> bool:
    """Whether the name *imported* binds is a module, class or function (judged at run time when it was bound)."""
    missing = object()
    live = (ctx.module_namespace or {}).get(imported.local, missing)
    if live is not missing:
        return isinstance(live, _DEFINITIONS)
    index, here = ctx.source_index, ctx.source_module
    return imported.module is None or index is not None and here is not None and _imports_a_module(imported, here, index)


def _imports_a_module(imported: ImportInfo, here: SourceModule, index: SourceIndex, depth: int = 4) -> bool:
    """Whether ``from m import name`` binds a module: ``m.name`` has a file, or ``m`` itself imports it as one."""
    if imported.module is None:
        return True
    target = imported.module + imported.name if imported.module.endswith(".") else f"{imported.module}.{imported.name}"
    if index.import_path(here, target) is not None:
        return True
    owner = index.import_from(here, imported.module)
    if owner is None or depth == 0:
        return False
    found = next((i for i in reversed(owner.symbols.imports) if i.local == imported.name), None)
    return found is not None and _imports_a_module(found, owner, index, depth - 1)


def _module_class(sym: VariableSymbol, ctx: StubContext) -> str | None:
    """The ``module.Class`` a bare ``Name = module.Class`` assignment aliases, or ``None``.

    The root must be a module the source imports plainly; the value must be a class (from the runtime when the
    module was imported, else judged by its capitalised name).
    """
    value = sym.ast_info.value_repr if sym.ast_info is not None else None
    parts = value.split(".") if value else []
    if len(parts) < 2 or not all(p.isidentifier() for p in parts):
        return None
    root = parts[0]
    if ctx.module_namespace:
        if not isinstance(ctx.module_namespace.get(root), _builtin_types.ModuleType):
            return None
        return value if isinstance(sym.live_value, type) else None
    module = ctx.source_module
    imports = module.symbols.imports if module is not None else []
    if not any(i.module is None and i.local == root for i in imports):
        return None
    return value if parts[-1][:1].isupper() else None


def _live_function(sym: VariableSymbol, ctx: StubContext) -> str:
    """The ``def`` of a module name bound to a function made at run time (``red = _make("red")``)."""
    from .functions import generate_function_stub

    return generate_function_stub(FunctionSymbol(sym.name, sym.lineno, live_func=sym.live_value), ctx)
