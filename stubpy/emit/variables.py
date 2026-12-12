"""
Module-level variable stubs.
"""
from __future__ import annotations

import functools
import inspect
import types as _builtin_types

from stubpy.analysis.symbols.models import FunctionSymbol, OverloadGroup, VariableSymbol
from stubpy.emit.typetext import Binder, bind_own_imports
from stubpy.state.context import StubContext
from stubpy.state.diagnostics import Stage

from .annotations.private_aliases import inline_private_aliases
from .annotations.source import signature_text
from .partials import generate_partial_stub, generate_static_partial_stub, partial_annotation
from .typetext import MemberKind, MemberType, SourceText, accept, render_type


def generate_variable_stub(sym: VariableSymbol, ctx: StubContext) -> str:
    """Generate a ``name: Type`` line for a module-level variable.

    Uses the source annotation, else the inferred type (noted as an INFO
    diagnostic).  ``name = func`` re-binding a function of the module stays
    an assignment; an untyped name the module's ``__all__`` lists or another module of the run imports
    becomes ``Incomplete``; anything else untyped returns ``""``.  A bare ``Final``
    keeps an ``= ...`` initializer, which it needs to be valid. A ``functools.partial``
    becomes a ``def`` with the parameters left open (``partial[T]`` without a
    live module).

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
    raw = inline_private_aliases(sym.annotation_str, ctx.module_namespace, ctx) if sym.annotation_str else None
    type_str = signature_text(MemberKind.VARIABLE, raw, ctx.module_namespace or None, ctx) or None
    if type_str is not None and type_str.rpartition(".")[2] == "Final":
        return f"{sym.name}: {type_str} = ..."
    if type_str is None and sym.live_value is None and sym.ast_info is not None:
        type_str = partial_annotation(sym.ast_info.value_repr)
        value = sym.ast_info.value_repr or ""
        bound_method = type_str is None and "." in value and all(p.isidentifier() for p in value.split("."))
        if type_str is not None or bound_method:  # ``partial(f, ...)``, or ``get = _REG.get`` (self bound)
            stub = generate_static_partial_stub(sym.name, value, ctx)
            if stub is not None:
                return stub

    if type_str is None and (alias := _implicit_alias(sym, ctx)) is not None:
        Binder(ctx).record_import("TypeAlias", "from typing import TypeAlias", overwrite=False)
        return f"{sym.name}: TypeAlias = {bind_own_imports(alias, ctx)}"
    if type_str is None:
        if sym.inferred_type_str:
            type_str = sym.inferred_type_str
            ctx.diagnostics.info(
                Stage.EMIT,
                sym.name,
                f"Inferred type {type_str!r} for {sym.name!r} from"
                f" {'literal default' if sym.live_value is None else 'runtime value'}.",
            )
        elif (target := _rebound_function(sym, ctx)) is not None:
            return f"{sym.name} = {bind_own_imports(target, ctx)}"
        elif (target := _module_class(sym, ctx)) is not None:
            Binder(ctx).record_import("TypeAlias", "from typing import TypeAlias", overwrite=False)
            return f"{sym.name}: TypeAlias = {bind_own_imports(target, ctx)}"
        elif sym.name in ctx.requested_names or sym.name in (ctx.all_exports or ()):
            type_str = "Incomplete"
            Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)
        else:
            ctx.diagnostics.info(
                Stage.EMIT,
                sym.name,
                f"No annotation and no inferrable type for {sym.name!r}; omitting from stub.",
            )
            return ""

    return f"{sym.name}: {bind_own_imports(type_str, ctx)}"


def _implicit_alias(sym: VariableSymbol, ctx: StubContext) -> str | None:
    """The value of an untyped ``Name = A | B`` / ``Name = list[A]`` alias, or ``None``.

    The source text is kept when every name in it binds in the stub; otherwise the runtime value is rendered.
    """
    value = sym.live_value
    parameterized = isinstance(value, (_builtin_types.GenericAlias, _builtin_types.UnionType)) or (
        type(value).__module__ in ("typing", "typing_extensions")
        and all(inspect.getattr_static(value, a, None) is not None for a in ("__origin__", "__args__")))
    if not parameterized:
        return None
    source = sym.ast_info.value_repr if sym.ast_info is not None else None
    home = ctx.module_namespace or None
    member = MemberType(MemberKind.VARIABLE, source=SourceText(source, home) if source else None, runtime=value)
    found = render_type(member, ctx)
    if found is None or not found.text or "<" in found.text:
        return None
    return accept(found, ctx)


def _rebound_function(sym: VariableSymbol, ctx: StubContext) -> str | None:
    """The module function a bare ``name = func`` assignment re-binds, or ``None``."""
    value = sym.ast_info.value_repr if sym.ast_info is not None else None
    if not value or not value.isidentifier() or ctx.symbol_table is None:
        return None
    found = ctx.symbol_table.get(value, hidden=True)
    return value if isinstance(found, (FunctionSymbol, OverloadGroup)) else None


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
