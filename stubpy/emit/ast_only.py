"""
AST-only emission: signatures and class stubs synthesised without a live module.
"""
from __future__ import annotations

import ast
import dataclasses

from stubpy._names import declared_dunder, hidden, is_dunder
from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo
from stubpy.emit._constants import ASYNC_ITERATOR_RETURN, IMPLICIT_CLASSMETHODS
from stubpy.emit.typetext import (
    Binder,
    accept,
    bind_written_name,
    binds_in_stub,
    class_scope,
    hidden_member,
    rebind,
    written_decorator,
)
from stubpy.state.context import StubContext

from ._defs.ast_params import params_from_raw
from ._defs.branch_overloads import branch_overloads
from ._defs.decorated import decorated_return
from ._defs.forwarded_docs import forwarded_docstring, own_param_names
from ._defs.inferred import documented_types, inferred_return_text, with_callee_types
from ._defs.inherited import static_inherited
from ._defs.layout import format_def, hinted_def
from ._defs.overload_forward import forwarded_python_overloads, under_each_overload
from ._defs.reads import with_reads
from ._defs.variadic_notes import warn_dynamic_kwargs
from ._members.ast_attributes import attribute_lines, nested_alias_lines, with_type_ignores
from ._members.attrs import attrs_field_lines, attrs_init_lines
from ._members.dunders import dunder_param_types, dunder_return
from ._members.inherited_property import inherited_accessor
from ._members.instance_attrs import declared_names, source_attribute_lines
from ._members.listed_members import used_nested
from ._members.transforms import transform_decorators
from ._source.abstract import abstract_metaclass
from ._source.ast_branches import branch_groups, branch_lines, unbranched
from ._source.static import static_params
from .annotations import format_param
from .annotations.params import raw_key
from .annotations.source import return_text
from .branches import Unit
from .decorators import bare_in_source, decorator_base_name, stub_decorators
from .docstrings import docstring_block
from .signature import (
    generic_name,
    receiver_name,
    receiver_text,
    render_params,
    structural_return,
    with_separators,
)


def _swapped(owner: ClassInfo | None, old: FunctionInfo, new: FunctionInfo) -> ClassInfo | None:
    """*owner* with method *old* replaced by *new*, so source resolution finds the variant."""
    if owner is None:
        return None
    return dataclasses.replace(owner, methods=[new if m is old else m for m in owner.methods])


def _qualified(owner: ClassInfo, ctx: StubContext) -> str:
    """*owner*'s dotted name in its module (``Outer.Inner``), so a nested class is named from any scope."""
    pending = [(c, c.name) for c in ctx.source_module.symbols.classes] if ctx.source_module is not None else []
    while pending:
        cls, dotted = pending.pop()
        if cls is owner or (cls.name, cls.lineno) == (owner.name, owner.lineno):
            return dotted
        pending.extend((c, f"{dotted}.{c.name}") for c in cls.classes)
    return owner.name


def emit_method_from_ast(minfo: FunctionInfo, ctx: StubContext, indent: str = "    ",
                         owner: ClassInfo | None = None) -> list[str]:
    """Return the stub lines of a method from its AST info.

    Only stub-relevant decorators are kept. With its *owner* class,
    variadics are resolved from source when the module was not imported.

    Parameters
    ----------
    minfo : FunctionInfo
        The method's AST info.
    ctx : StubContext
        The current run context.
    indent : str, optional
        The indentation of the stub lines. Defaults to four spaces.
    owner : ClassInfo, optional
        The class owning the method. Defaults to None.

    Returns
    -------
    list of str
        The stub lines.

    See Also
    --------
    emit_class_from_ast : Emits a whole class.

    Examples
    --------
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> method = ast_harvest("class A:\\n    def f(self, x: int) -> str: ...").classes[0].methods[0]
    >>> emit_method_from_ast(method, StubContext())
    ['    def f(self, x: int) -> str: ...']
    """
    decorators = stub_decorators(minfo.decorators)
    bases = {decorator_base_name(d) for d in decorators}
    implicit = minfo.name in IMPLICIT_CLASSMETHODS
    is_cls = "classmethod" in bases or implicit
    is_sta = "staticmethod" in bases and not implicit
    keyword = "async def" if minfo.is_async else "def"
    body = docstring_block(minfo.docstring, indent + "    ") if ctx.config.include_docstrings else "..."

    bare = bare_in_source(minfo.decorators)
    lines = [f"{indent}@{written_decorator(dec, ctx, bound=dec in bare)}" for dec in decorators]
    if lines and minfo.decorator_type_ignore:
        lines[0] += f"  {minfo.decorator_type_ignore}"  # where type checkers report an overload
    hinted = hinted_def(indent, keyword, minfo.name, minfo.hint_signature, ctx, body) if minfo.hint_signature else None
    if hinted is not None:
        return lines + hinted
    if owner is not None and not is_sta:
        py_overloads = forwarded_python_overloads(minfo, ctx, indent, owner, "cls" if is_cls else "self", keyword)
        if py_overloads is not None:
            return under_each_overload(lines, py_overloads)
    branched = branch_overloads(minfo, ctx, lambda info: emit_method_from_ast(
        info, ctx, indent, _swapped(owner, minfo, info)))
    if branched is not None:
        return branched

    raw_anns = minfo.raw_arg_annotations or {}
    inferred = getattr(minfo, "raw_arg_inferred_types", {}) or {}
    documented = documented_types(None, minfo, ctx)
    inherited = static_inherited(minfo, owner, ctx)
    ret_str = minfo.hint_returns or decorated_return(minfo, ctx, method=not is_sta) or return_text(
        minfo.raw_return_annotation, ctx)
    if not ret_str and not documented.returns and inherited is not None:
        ret_str = accept(inherited.returns(), ctx) or ""
    ret_str = ret_str or (
        structural_return(minfo) or (ASYNC_ITERATOR_RETURN if minfo.is_async_generator else "")
    ) or (dunder_return(minfo.name, ctx) if owner is not None else "") or inferred_return_text(
        minfo, ctx, _qualified(owner, ctx) if owner is not None else None)
    ret_str = ret_str or documented.returns or ""

    raw_params = list(minfo.raw_params)
    own = {rp.name for rp in raw_params}
    receiver, receiver_as = "", "cls" if is_cls else "self"
    if not is_sta and raw_params and raw_params[0].kind in ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD"):
        receiver = raw_anns.get(raw_params[0].name) or ""
        receiver_as = receiver_name(receiver_as, raw_params[0].name, [rp.name for rp in raw_params[1:]])
        raw_params = raw_params[1:]
    resolved = static_params(minfo, ctx, owner) if owner is not None else None
    if resolved is not None:
        warn_dynamic_kwargs(f"{owner.name}.{minfo.name}", resolved, minfo, ctx)
    params_with_hints = with_reads(
        resolved if resolved is not None else params_from_raw(raw_params, skip_receiver_names=False), minfo,
    )
    if not is_sta and resolved is not None:
        params_with_hints = [(p, h) for p, h in params_with_hints if p.name != receiver_as]
    params_with_hints = with_separators(params_with_hints)
    self_prefix = [] if is_sta else [receiver_text(receiver_as, rebind(receiver, ctx))]
    protocol = dunder_param_types(minfo.name, [p for p, _ in params_with_hints]) if owner is not None else {}
    ds_types = with_callee_types(params_with_hints, None, minfo, dict(documented.params), ctx)
    param_strs = self_prefix + render_params(params_with_hints, lambda p, h: format_param(
        p, h, ctx,
        raw_ann_override=raw_anns.get(raw_key(p)),
        docstring_type=ds_types.get(p.name),
        inferred_type=inferred.get(p.name) or protocol.get(p.name),
        inherited=None if inherited is None or p.name not in own or raw_anns.get(raw_key(p))
        or isinstance(p.annotation, str) or p.name in ds_types else inherited.param(p),
    ))
    ret_part = f" -> {rebind(ret_str, ctx)}" if ret_str else ""
    doc = forwarded_docstring(minfo.docstring, params_with_hints, own_param_names(None, minfo), param_strs, ctx)
    if doc is not None:
        body = docstring_block(doc, indent + "    ")

    n_params = len(param_strs) - len(self_prefix)
    lines.extend(format_def(indent, keyword, generic_name(minfo.name, minfo, ctx), param_strs, ret_part, n_params, body,
                            type_ignore=minfo.type_ignore))
    return lines


def keeps_method(name: str, ctx: StubContext) -> bool:
    """Return whether a method belongs in a stub.

    Dunders are kept unless the interpreter manages them; private names only when ``include_private`` is set.

    Parameters
    ----------
    name : str
        The method name.
    ctx : StubContext
        The current run context.

    Returns
    -------
    bool
        True when the method is kept.

    Examples
    --------
    >>> keeps_method("__init__", StubContext()), keeps_method("_helper", StubContext())
    (True, False)
    """
    if is_dunder(name):
        return declared_dunder(name)
    return not hidden_member(name, ctx)


def method_lines(ci: ClassInfo, ctx: StubContext, indent: str, owner: ClassInfo | None = None) -> list[str]:
    """Return the stub lines of a class's methods.

    An implementation that has ``@overload`` variants is dropped, and
    duplicate variants are written once.

    Parameters
    ----------
    ci : ClassInfo
        The class whose methods are emitted.
    ctx : StubContext
        The current run context.
    indent : str
        The indentation of the stub lines.
    owner : ClassInfo, optional
        The class used to resolve variadics. Defaults to *ci*.

    Returns
    -------
    list of str
        The stub lines.

    See Also
    --------
    emit_method_from_ast : Emits one method.

    Examples
    --------
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> ci = ast_harvest("class A:\\n    def f(self): ...\\n    def _g(self): ...").classes[0]
    >>> method_lines(ci, StubContext(), "")
    ['def f(self): ...']
    """
    owner = owner if owner is not None else ci
    overloaded = {m.name for m in ci.methods if m.is_overload}
    lines: list[str] = []
    variants: set[tuple[str, ...]] = set()
    for minfo in ci.methods:
        if (minfo.name in overloaded and not minfo.is_overload) or minfo.hint_ignore:
            continue
        if minfo.is_overload:
            key = tuple(emit_method_from_ast(minfo, ctx, indent))
            if key in variants:
                continue
            variants.add(key)
        if keeps_method(minfo.name, ctx):
            accessor = inherited_accessor(minfo, ci, ctx, indent)
            if accessor is not None:
                lines.extend(accessor[0])
                minfo = accessor[1]
            lines.extend(emit_method_from_ast(minfo, ctx, indent, owner))
    for alias in method_aliases(ci, ctx):
        if keeps_method(alias.name, ctx):
            lines.extend(emit_method_from_ast(alias, ctx, indent, owner))
    return lines


def method_aliases(ci: ClassInfo, ctx: StubContext) -> list[FunctionInfo]:
    """The class-body aliases of methods (``__call__ = apply``, ``name = Base.method``), each as the aliased
    method renamed; overloads and a property's setter and deleter (``@c.setter``) come along."""
    own: dict[str, list[FunctionInfo]] = {}
    for m in ci.methods:
        own.setdefault(m.name, []).append(m)
    aliases: list[FunctionInfo] = []
    for attr in ci.attributes:
        if attr.annotation_str is not None or attr.name in own:
            continue
        variants = _aliased(attr.value_repr or "", own, ctx)
        if variants:
            own[attr.name] = [_renamed(v, attr.name) for v in variants]
            aliases.extend(v for v in own[attr.name] if not v.hint_ignore)
    return aliases


def _renamed(method: FunctionInfo, name: str) -> FunctionInfo:
    """*method* as *name*, its accessor decorators too (``@coeffs.setter`` becomes ``@c.setter``)."""
    decorators = [f"{name}.{d.partition('.')[2]}" if d.partition(".")[0] == method.name else d
                  for d in method.decorators]
    return dataclasses.replace(method, name=name, decorators=decorators)


def _aliased(value: str, own: dict[str, list[FunctionInfo]], ctx: StubContext) -> list[FunctionInfo]:
    """The variants of the method *value* names: one of the class's own, or ``Class.method`` of a module class."""
    try:
        node = ast.parse(value, mode="eval").body
    except SyntaxError:
        return []
    if isinstance(node, ast.Name):
        found = own.get(node.id, [])
    elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and ctx.symbol_table is not None:
        sym = ctx.symbol_table.get_class(node.value.id)
        methods = sym.ast_info.methods if sym is not None and sym.ast_info is not None else []
        found = [m for m in methods if m.name == node.attr and "classmethod" not in m.decorators]  # bound to it: a preset
    else:
        return []
    overloads = [m for m in found if m.is_overload]
    getter = next((i for i in range(len(found) - 1, -1, -1) if "property" in found[i].decorators), None)
    if overloads or getter is None:
        return overloads or found[-1:]
    accessors = {f"{found[getter].name}.{part}" for part in ("setter", "deleter")}
    return [found[getter], *(m for m in found[getter + 1:] if accessors & set(m.decorators))]


def _nested_lines(ci: ClassInfo, ctx: StubContext, indent: str) -> list[str]:
    used = used_nested(ci)
    return [
        emit_class_from_ast(nested, ctx, indent) for nested in ci.classes
        if not nested.hint_ignore and (not hidden(nested.name, ctx.config) or nested.name in used)
    ]


def member_text(group: ClassInfo, ctx: StubContext) -> str:
    """Return the unindented stubs of one branch's members.

    Attributes come first, then nested classes, then methods.

    Parameters
    ----------
    group : ClassInfo
        A class holding one branch's members, from :func:`branch_groups`.
    ctx : StubContext
        The current run context.

    Returns
    -------
    str
        The members' stub text.

    Examples
    --------
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> ci = ast_harvest("class A:\\n    x: int\\n    def f(self): ...").classes[0]
    >>> print(member_text(ci, StubContext()))
    x: int
    <BLANKLINE>
    def f(self): ...
    """
    lines = attribute_lines(group, ctx, "") + _nested_lines(group, ctx, "")
    methods = method_lines(group, ctx, "")
    return "\n".join(lines + ([""] if lines and methods else []) + methods)


_FUNCTIONAL_BASES = frozenset({"namedtuple", "NamedTuple", "TypedDict"})


def _stub_base(text: str, ctx: StubContext) -> str | None:
    """*text* when a stub can spell it as a base, else ``Incomplete``; ``None`` drops a keyword computed by a call
    (``metaclass=make_meta()``).

    A base computed by a call (``type(importlib)``) only exists at runtime; the functional ``namedtuple`` /
    ``NamedTuple`` / ``TypedDict`` forms are kept because type checkers understand them. A name the stub
    does not bind (a module variable it leaves out) is ``Incomplete`` too.
    """
    keyword, sep, value = text.partition("=")
    if sep and keyword.strip().isidentifier():
        try:
            computed = isinstance(ast.parse(value, mode="eval").body, ast.Call)
        except SyntaxError:
            computed = False
        if computed:
            return None
        bind_written_name(value, ctx)
        return text
    try:
        node = ast.parse(text, mode="eval").body
    except SyntaxError:
        return text
    calls = [n for n in ast.walk(node) if isinstance(n, ast.Call)]
    functional = calls == [node] and _called_name(node) in _FUNCTIONAL_BASES
    if functional or not calls and binds_in_stub(text, ctx):
        return bind_written_name(text, ctx)
    if calls and _type_of_module(node, ctx):
        Binder(ctx).record_import("types", "import types", overwrite=False)
        return "types.ModuleType"
    Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)
    return "Incomplete"


def _type_of_module(node: ast.expr, ctx: StubContext) -> bool:
    """True for ``type(mod)`` where the module binds *mod* with ``import mod`` (``type(importlib)``)."""
    if not (isinstance(node, ast.Call) and _called_name(node) == "type" and len(node.args) == 1 and not node.keywords
            and isinstance(node.args[0], ast.Name)):
        return False
    statement = (ctx.import_map or {}).get(node.args[0].id, "")
    names = ctx.import_map or {}
    return statement.startswith("import ") and "type" not in names and names.get("types", "import types") == "import types"


def _called_name(call: ast.Call) -> str:
    func = call.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def emit_class_from_ast(ci: ClassInfo, ctx: StubContext, indent: str = "") -> str:
    """Return a class stub built from AST info alone.

    Contains decorators, bases, attributes, nested classes and methods;
    members inside version branches follow, wrapped in their ``if`` blocks.

    Parameters
    ----------
    ci : ClassInfo
        The class's AST info.
    ctx : StubContext
        The current run context.
    indent : str, optional
        The indentation of the ``class`` line. Defaults to ``""``.

    Returns
    -------
    str
        The class stub, without a trailing newline.

    See Also
    --------
    emit_method_from_ast : Emits one method.

    Examples
    --------
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> ci = ast_harvest("class A:\\n    x: int\\n    def f(self) -> str: ...").classes[0]
    >>> print(emit_class_from_ast(ci, StubContext()))
    class A:
        x: int
    <BLANKLINE>
        def f(self) -> str: ...
    """
    dotted = _qualified(ci, ctx)
    nested = {c.name: f"{dotted}.{c.name}" for c in ci.classes}
    nested |= {a.name: nested[a.value_repr] for a in ci.attributes
               if a.annotation_str is None and a.value_repr in nested and a.value_repr != a.name}
    with class_scope(ast_member_names(ci), ctx, nested, owner=dotted):
        return _class_from_ast(ci, ctx, indent)


def ast_member_names(ci: ClassInfo) -> set[str]:
    """The names the class body of *ci* binds: methods, attributes and instance attributes."""
    return {m.name for m in ci.methods} | {a.name for a in (*ci.attributes, *ci.instance_attributes)}


def _class_from_ast(ci: ClassInfo, ctx: StubContext, indent: str) -> str:
    groups = branch_groups(ci)
    ci = unbranched(ci) if groups else ci
    bases = [b for b in (_stub_base(b, ctx) for b in ci.bases) if b is not None]
    meta = abstract_metaclass(ci, ctx)
    if meta is not None:
        Binder(ctx).record_import(meta, f"from abc import {meta}", overwrite=False)
        bases.append(f"metaclass={meta}")
    base_str = f"({', '.join(bases)})" if bases else ""
    bare = bare_in_source(ci.decorators)
    lines: list[str] = [f"{indent}@{written_decorator(d, ctx, bound=d in bare)}" for d in stub_decorators(ci.decorators)]
    lines += [f"{indent}@{bind_written_name(d, ctx)}" for d in transform_decorators(ci, ctx)]
    lines.append(f"{indent}class {generic_name(ci.name, ci, ctx)}{base_str}:")
    inner = indent + "    "

    body = attribute_lines(ci, ctx, inner)
    body += attrs_field_lines(ci, ctx, inner, declared_names(body, ci))
    from ._presets.assignments import preset_assignment_lines
    presets = preset_assignment_lines(ci, declared_names(body, ci), ctx, inner)
    body += source_attribute_lines(ci, declared_names(body, ci) | set(presets), ctx, inner)
    body += [line for lines in presets.values() for line in lines]
    body = with_type_ignores(body, ci)
    if ctx.config.include_docstrings and ci.docstring and ci.docstring.strip():
        doc = docstring_block(ci.docstring, inner)
        body.insert(0, f"{inner}{doc}")
        if len(body) > 1:
            body.insert(1, "")
    body.extend(_nested_lines(ci, ctx, inner))
    if aliases := nested_alias_lines(ci, ctx, inner):
        body.extend(["", *aliases])
    methods = attrs_init_lines(ci, ctx, inner) + method_lines(ci, ctx, inner)
    if body and methods:
        body.append("")
    body.extend(methods)
    blocks = branch_lines([Unit(member_text(g, ctx), False, path) for path, g in groups], inner, ctx)
    if body and blocks:
        body.append("")
    body.extend(blocks)
    lines.extend(body or [f"{inner}..."])
    return "\n".join(lines)
