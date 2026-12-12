"""
TypeVar, TypeAlias, NewType, ParamSpec and TypeVarTuple declaration stubs.
"""
from __future__ import annotations

import ast
import builtins
import sys

from stubpy.analysis.symbols.models import AliasSymbol
from stubpy.emit.typetext import (
    MISSING,
    Binder,
    MemberKind,
    MemberType,
    SourceText,
    accept,
    bind_own_imports,
    render_type,
)
from stubpy.state.context import StubContext

from .annotations.style import style_text


def resolve_alias_style(ctx: StubContext) -> str:
    """Return the effective alias style, ``"pep695"`` or ``"compatible"``.

    Reads ``alias_style`` from the config; ``"auto"`` picks ``"pep695"`` on
    Python 3.12 and later, and unknown values fall back to ``"compatible"``.

    Parameters
    ----------
    ctx : StubContext
        The current run context.

    Returns
    -------
    str
        ``"pep695"`` or ``"compatible"``.

    See Also
    --------
    generate_alias_stub : Uses the style to write a type alias.

    Examples
    --------
    >>> resolve_alias_style(StubContext()) == "compatible"
    True
    """
    style = getattr(ctx.config, "alias_style", "compatible")
    if style == "auto":
        return "pep695" if sys.version_info >= (3, 12) else "compatible"
    return style if style in ("pep695", "compatible") else "compatible"


def generate_alias_stub(sym: AliasSymbol, ctx: StubContext) -> str:
    """Re-emit a type alias or TypeVar-style declaration from its source text.

    Type aliases follow ``alias_style``: ``Name: TypeAlias = rhs``
    (compatible) or ``type Name = rhs`` (pep695); a generic PEP 695 alias
    (``type Pair[T] = ...``) keeps its own syntax, which its source already needs.
    Inside a version branch the compatible form is always used, so the stub
    parses on older Pythons. TypeVar, ParamSpec, TypeVarTuple and NewType
    always emit ``Name = Kind(...)``.

    Parameters
    ----------
    sym : AliasSymbol
        The alias symbol.
    ctx : StubContext
        The current run context.

    Returns
    -------
    str
        One declaration line, or ``""`` without AST data.

    See Also
    --------
    resolve_alias_style : Picks the alias style.

    Examples
    --------
    >>> from stubpy.analysis.harvest import TypeVarInfo
    >>> tv = TypeVarInfo(name="T", lineno=1, kind="TypeVar", source_str="TypeVar('T')")
    >>> generate_alias_stub(AliasSymbol("T", lineno=1, ast_info=tv), StubContext())
    "T = TypeVar('T')"
    """
    ai = sym.ast_info
    if ai is None:
        return ""

    if ai.kind == "TypeAlias":
        rhs = _value_text(sym, ctx)
        if rhs and rhs.strip() == sym.name and isinstance(getattr(builtins, sym.name, None), type):
            Binder(ctx).record_import("builtins", "import builtins", overwrite=False)
            rhs = f"builtins.{sym.name}"  # str = str (a compat module) would otherwise alias itself
        if ai.type_params:
            return f"type {sym.name}[{', '.join(ai.type_params)}] = {rhs}"
        if resolve_alias_style(ctx) == "pep695" and not sym.branch:
            return f"type {sym.name} = {rhs}" if rhs else f"type {sym.name}"
        Binder(ctx).record_written(["TypeAlias"])
        return f"{sym.name}: TypeAlias = {rhs}" if rhs else f"{sym.name}: TypeAlias"

    if ai.kind == "namedtuple" and isinstance(sym.live_obj, type) and not _literal_call(ai.source_str):
        from .special.namedtuple import generate_namedtuple_stub

        return generate_namedtuple_stub(sym.live_obj, ctx)  # fields built at runtime ([*Base._fields, "pk"])
    if ai.kind == "namedtuple" and not _literal_call(ai.source_str):
        Binder(ctx).record_import("Any", "from typing import Any", overwrite=False)
        return (f"class {sym.name}(tuple[Any, ...]):  # fields computed at runtime\n"
                "    def __getattr__(self, name: str) -> Any: ...")
    if ai.source_str:
        return f"{sym.name} = {bind_own_imports(_unquoted_type_args(ai.source_str), ctx)}"
    return ""


def _value_text(sym: AliasSymbol, ctx: StubContext) -> str:
    """The value of type alias *sym*: its source text when every name in it binds, else its runtime value, else
    the source text as written (styled, names bound through the module's imports)."""
    text = sym.ast_info.source_str if sym.ast_info is not None else None
    if not text:
        return ""
    home = ctx.module_namespace or None
    runtime = sym.live_obj if home is not None and sym.live_obj is not None else MISSING
    if isinstance(runtime, str) or getattr(runtime, "__value__", MISSING) is not MISSING:
        runtime = MISSING  # a string alias value or a ``type`` statement: its text is the value
    member = MemberType(MemberKind.ALIAS_VALUE, source=SourceText(text, home), runtime=runtime,
                        fallback=SourceText(style_text(text, ctx)), scope=type_param_names(sym.ast_info.type_params))
    return accept(render_type(member, ctx), ctx) or ""


def type_param_names(params: list[str]) -> frozenset[str]:
    """The names PEP 695 type parameters (as source text) bind.

    Examples
    --------
    >>> sorted(type_param_names(["T: int", "*Ts", "**P"]))
    ['P', 'T', 'Ts']
    """
    return frozenset(p.lstrip("*").split(":")[0].split("=")[0].strip() for p in params)


def _literal_call(call: str | None) -> bool:
    """True when every argument of *call* is a literal a type checker can read (no ``*`` splices or names).

    Examples
    --------
    >>> _literal_call("namedtuple('P', ['x', 'y'])"), _literal_call("namedtuple('P', [*Base._fields, 'pk'])")
    (True, False)
    """
    try:
        node = ast.parse(call or "", mode="eval").body
    except SyntaxError:
        return False
    if not isinstance(node, ast.Call):
        return False
    try:
        for arg in [*node.args, *(k.value for k in node.keywords)]:
            ast.literal_eval(arg)
    except ValueError:
        return False
    return True


def _unquoted_type_args(call: str) -> str:
    """*call* (``TypeVar('T', 'date', bound='Base')``) with its string type arguments unquoted.

    The name stays quoted; a stub needs no forward-reference quotes, and unquoted names get imported.

    Examples
    --------
    >>> _unquoted_type_args("TypeVar('T', int, 'date', bound='Base')")
    "TypeVar('T', int, date, bound=Base)"
    >>> _unquoted_type_args("NewType('UserId', int)")
    "NewType('UserId', int)"
    """
    try:
        node = ast.parse(call, mode="eval").body
    except SyntaxError:
        return call
    if not isinstance(node, ast.Call) or not node.args:
        return call
    changed = False

    def unquote(value: ast.expr) -> ast.expr:
        nonlocal changed
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            try:
                parsed = ast.parse(value.value, mode="eval").body
            except SyntaxError:
                return value
            changed = True
            return parsed
        return value

    node.args[1:] = [unquote(a) for a in node.args[1:]]
    for kw in node.keywords:
        if kw.arg in ("bound", "default"):
            kw.value = unquote(kw.value)
    return ast.unparse(node) if changed else call
