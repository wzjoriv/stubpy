"""
Method stubs: regular, class, static, abstract, async, property and cached-property methods.
"""
from __future__ import annotations

import builtins
import functools
import inspect
import re
import sys
from typing import Any

from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo
from stubpy.analysis.hints import is_ignored, returns_hint, signature_hint
from stubpy.analysis.imports import scan_import_statements
from stubpy.emit._constants import (
    ASYNC_ITERATOR_RETURN,
    IMPLICIT_CLASSMETHODS,
    KW_SEP_NAME,
    METHOD_INNER_DECORATORS,
    METHOD_OUTER_DECORATORS,
    POS_SEP_NAME,
)
from stubpy.emit.typetext import (
    Binder,
    MemberKind,
    TypeText,
    accept,
    rebind,
    written_decorator,
)
from stubpy.resolve import (
    get_hints_for_method,
    get_raw_params,
    hints_of,
    resolve_params,
    signature_of,
    unwrap_callable,
    unwrap_descriptor,
)
from stubpy.state.context import StubContext
from stubpy.state.diagnostics import Stage

from ._defs.ast_params import build_ast_only_params
from ._defs.branch_overloads import branch_overloads
from ._defs.decorated import decorated_return
from ._defs.forwarded import forwarded_overloads
from ._defs.forwarded_docs import forwarded_docstring, own_param_names
from ._defs.inferred import default_type, documented_types, inferred_return_text, with_callee_types
from ._defs.inherited import Inherited, live_inherited
from ._defs.layout import format_def, hinted_def
from ._defs.overload_forward import forwarded_python_overloads, under_each_overload
from ._defs.reads import with_reads
from ._defs.variadic_notes import forwarding_callees, note_compiled_overloads, warn_dynamic_kwargs
from ._members.descriptors import is_abstract_method, is_async_callable, is_async_generator
from ._members.dunders import dunder_param_types, dunder_return, protocol_params
from ._members.method_lookup import class_info_of, descriptor_function, function_ast_infos, method_ast_info
from ._members.properties import cached_property_stub, property_stub
from ._source.static import refine_live
from ._source.transparent import adopt_wrapped
from .annotations import format_param
from .annotations.params import raw_key
from .annotations.source import hint_text, return_text, signature_text
from .decorators import bare_in_source, decorator_base_name, stub_decorators
from .docstrings import docstring_block, make_docstring_body
from .signature import (
    generic_name,
    receiver_name,
    receiver_text,
    render_params,
    structural_return,
    with_separators,
)


def _type_ignore(cls: type, method_name: str, method_info: FunctionInfo | None) -> str | None:
    """The source's ``# type: ignore[...]`` for the method, or ``# type: ignore[override]`` for a ``__hash__`` that
    restores hashing a base disabled (a base defining ``__eq__`` gets ``__hash__ = None``; the stub says so)."""
    written = method_info.type_ignore if method_info is not None else None
    if written is None and method_name == "__hash__" and any(
            "__hash__" in vars(base) and vars(base)["__hash__"] is None for base in cls.__mro__[1:]):
        return "# type: ignore[override]"
    return written


def _method_params(cls: type, method_name: str, ctx: StubContext,
                   method_info: FunctionInfo | None) -> list[tuple[inspect.Parameter, dict[str, Any]]]:
    """Return the method's params, resolving variadics unless the config disables it.

    A method whose runtime callable has no readable signature (a C function a decorator returned) takes
    the source parameters.
    """
    live = unwrap_descriptor(inspect.getattr_static(cls, method_name, None))
    if method_info is not None and live is not None and signature_of(live) is None:
        return build_ast_only_params(method_info, skip_receiver=False)
    if getattr(ctx.config, "forward_kwargs", True) and getattr(ctx.config, "forward_args", True):
        params = resolve_params(
            cls, method_name,
            ast_info=method_info,
            namespace=ctx.module_namespace,
            ast_info_by_name=function_ast_infos(ctx),
        )
        owner = class_info_of(cls, ctx)
        return refine_live(params, method_info, ctx, owner) if owner is not None else params
    own_raw, own_hints = get_raw_params(cls, method_name)
    if own_raw is None:
        return []
    return [(p, own_hints) for p in own_raw]


def _note_unannotated(cls: type, method_name: str, params_with_hints: list, raw_anns: dict[str, str],
                      ds_types: dict[str, str], fn: Any, info: FunctionInfo | None,
                      ctx: StubContext) -> None:
    """Record an INFO diagnostic for each parameter left without any type."""
    for p, h in params_with_hints:
        if p.name in (KW_SEP_NAME, POS_SEP_NAME, "self", "cls"):
            continue
        if p.kind in (inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL):
            continue
        has_ann = _has_own_type(p, h, raw_anns, ds_types) or default_type(p, ds_types, fn, info, ctx) is not None
        if not has_ann:
            ctx.diagnostics.info(
                Stage.EMIT,
                f"{cls.__name__}.{method_name}",
                f"Parameter {p.name!r} has no annotation and no inferrable type; "
                "stub will emit bare name.",
            )


def _has_own_type(p: inspect.Parameter, h: dict[str, Any], raw_anns: dict[str, str], ds_types: dict[str, str]) -> bool:
    return bool(
        h.get(p.name) not in (None, inspect.Parameter.empty)
        or p.annotation is not inspect.Parameter.empty
        or raw_anns.get(raw_key(p))
        or (ds_types and p.name in ds_types)
    )


def _own_kinds(raw: Any) -> dict[str, Any]:
    """The method's own parameters (not those ``**kwargs`` resolution brought in), by name, to their kinds."""
    sig = signature_of(unwrap_callable(unwrap_descriptor(raw)))
    return {p.name: p.kind for p in sig.parameters.values()} if sig is not None else {}


def _inherited_param(inherited: Inherited | None, p: inspect.Parameter, h: dict[str, Any], own: dict[str, Any],
                     raw_anns: dict[str, str], ds_types: dict[str, str]) -> TypeText | None:
    """The base method's type for *p*, when *p* is one of the method's own parameters and has none of its own."""
    if inherited is None or own.get(p.name) != p.kind or _has_own_type(p, h, raw_anns, ds_types):
        return None
    return inherited.param(p)


def _source_decorators(method_info: FunctionInfo | None, indent: str, kinds: frozenset[str],
                       ctx: StubContext) -> list[str]:
    """Return the decorator lines of the given *kinds* taken from the source, in source order."""
    if method_info is None:
        return []
    bare = bare_in_source(method_info.decorators)
    return [f"{indent}@{written_decorator(d, ctx, bound=d in bare)}" for d in stub_decorators(method_info.decorators)
            if decorator_base_name(d) in kinds]


def _receiver_name(raw: Any, default: str) -> str:
    """The name the stub gives the receiver of *raw*: see :func:`receiver_name`."""
    sig = signature_of(unwrap_descriptor(raw))
    params = list(sig.parameters.values()) if sig is not None else []
    if not params or params[0].kind not in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
        return default
    return receiver_name(default, params[0].name, [p.name for p in params[1:]])


def _receiver(raw: Any, method_info: FunctionInfo | None, default: str, ctx: StubContext) -> str:
    """Return ``self`` / ``cls``, annotated when the source annotates the receiver (``self: E``)."""
    sig = signature_of(unwrap_descriptor(raw))
    params = list(sig.parameters.values()) if sig is not None else []
    if not params or params[0].kind not in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD):
        return default
    first = params[0]
    text = method_info.raw_arg_annotations.get(first.name) if method_info is not None else None
    hints = get_hints_for_method(raw)
    owner = getattr(hints, "owner", None)
    home = getattr(owner, "__globals__", None) if owner is not None else ctx.module_namespace
    return receiver_text(default, signature_text(
        MemberKind.PARAM, text, home, ctx, runtime=hints.get(first.name, first.annotation), owner=owner))


def generate_method_stub(
    cls: type,
    method_name: str,
    ctx: StubContext,
    indent: str = "    ",
    class_info: ClassInfo | None = None,
) -> str:
    """Return the stub line(s) for a method defined directly on a class.

    Handles properties (with setters and deleters), cached properties,
    class / static / abstract / async methods, and resolves ``**kwargs`` /
    ``*args`` through the MRO. Wrapped callables (``functools.wraps``,
    ``lru_cache``, JIT dispatchers) are unwrapped first.

    Parameters
    ----------
    cls : type
        The class.
    method_name : str
        The attribute name, looked up in ``cls.__dict__``.
    ctx : StubContext
        The current run context.
    indent : str, optional
        The indentation of the stub lines. Defaults to four spaces.
    class_info : ClassInfo, optional
        The class's AST info; looked up in the symbol table when omitted. Defaults to None.

    Returns
    -------
    str
        The stub text, or ``""`` when the class does not define the name or it is ignored.

    See Also
    --------
    methods_defined_on : Lists the names to pass.
    generate_function_stub : The equivalent for module-level functions.

    Examples
    --------
    >>> class Point:
    ...     def scale(self, factor: float) -> "Point": ...
    >>> generate_method_stub(Point, "scale", StubContext())
    '    def scale(self, factor: float) -> Point: ...'
    """
    raw = cls.__dict__.get(method_name)
    if raw is None:
        return _signature_init(cls, ctx, indent) if method_name == "__init__" else ""
    built = descriptor_function(cls, method_name)
    if built is not None:
        return _built_method_stub(method_name, built, ctx, indent)
    method_info = method_ast_info(cls, method_name, ctx, class_info)
    if is_ignored(raw, method_info):
        return ""

    if isinstance(raw, functools.cached_property):
        return cached_property_stub(method_name, raw, ctx, indent)
    is_abstract = is_abstract_method(raw)
    if isinstance(raw, property):
        return property_stub(cls, method_name, raw, ctx, indent, is_abstract, _type_ignore(cls, method_name, method_info))
    branched = branch_overloads(method_info, ctx, lambda info: _method_stub(
        cls, method_name, raw, info, ctx, indent, class_info, is_abstract).split("\n"))
    if branched is not None:
        return "\n".join(branched)
    return _method_stub(cls, method_name, raw, method_info, ctx, indent, class_info, is_abstract)


def _built_method_stub(name: str, fn: Any, ctx: StubContext, indent: str) -> str:
    """``def name(self, ...)`` for a function a descriptor builds, from the signature it advertises."""
    body = make_docstring_body(fn, indent + "    ") if ctx.config.include_docstrings else "..."
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return f"{indent}def {name}(self, *args: Any, **kwargs: Any) -> Any: {body}"
    wrapped = getattr(fn, "__wrapped__", None)
    hints = hints_of(wrapped.__init__ if isinstance(wrapped, type) else wrapped) if wrapped is not None else {}
    params = [(p.replace(annotation=hints.get(p.name, p.annotation)), {}) for p in list(sig.parameters.values())[1:]]
    home = sys.modules.get(getattr(wrapped, "__module__", "") or "")
    if home is not None:
        texts = [p.annotation for p, _ in params if isinstance(p.annotation, str)]
        _import_from_home([*texts, sig.return_annotation], home, ctx)
    param_strs = ["self", *render_params(with_separators(params), lambda p, h: format_param(p, h, ctx))]
    ret = sig.return_annotation
    ret_text = signature_text(MemberKind.RETURN, None, vars(home) if home is not None else None, ctx, runtime=ret)
    ret_str = f" -> {ret_text}" if ret_text else ""
    return "\n".join(format_def(indent, "def", name, param_strs, ret_str, len(param_strs) - 1, body))


def _import_from_home(texts: list[Any], home: Any, ctx: StubContext) -> None:
    """Import the names that string annotations written in module *home* use, as *home* binds them.

    The annotations of a constructor a descriptor wraps (``Rect.__init__``) name types imported in the
    constructor's own module, often only under ``TYPE_CHECKING``; the stub of the descriptor's class needs them.
    """
    names = {n for t in texts if isinstance(t, str) for n in re.findall(r"(?<![\w.])([A-Za-z_]\w*)", t)}
    names -= set(ctx.module_namespace) | set(dir(builtins))
    if not names:
        return
    try:
        imports = scan_import_statements(inspect.getsource(home))
    except (OSError, TypeError, SyntaxError):
        imports = {}
    package = home.__name__ if hasattr(home, "__path__") else home.__name__.rpartition(".")[0]
    for name in sorted(names):
        stmt = imports.get(name)
        if stmt is not None and "\n" not in stmt:
            Binder(ctx).record_import(name, _absolute_from(stmt, package), overwrite=False)
        elif name in vars(home) and not name.startswith("__"):
            Binder(ctx).record_import(name, f"from {home.__name__} import {name}", overwrite=False)


def _absolute_from(stmt: str, package: str) -> str:
    """*stmt* with a relative ``from .mod import x`` resolved against *package*."""
    if not stmt.startswith("from ."):
        return stmt
    head, _, tail = stmt.partition(" import ")
    module = head[5:]
    level = len(module) - len(module.lstrip("."))
    parts = package.split(".")
    base = parts[: len(parts) - (level - 1)] if level > 1 else parts
    rest = module[level:]
    return f"from {'.'.join([*base, rest] if rest else base)} import {tail}"


def _signature_init(cls: type, ctx: StubContext, indent: str) -> str:
    """``def __init__`` from a ``__signature__`` the class sets without defining ``__init__``; ``""`` otherwise.

    A class that advertises its call signature this way (a generic ``__init__`` up the MRO, a per-class
    ``__signature__``) gets a stub ``__init__`` with exactly those parameters.
    """
    sig = cls.__dict__.get("__signature__")
    if not isinstance(sig, inspect.Signature):
        return ""
    params = [(p, {}) for p in sig.parameters.values()]
    if params and params[0][0].name in ("self", "cls"):
        params = params[1:]
    param_strs = ["self", *render_params(with_separators(params), lambda p, h: format_param(p, h, ctx))]
    return "\n".join(format_def(indent, "def", "__init__", param_strs, " -> None", len(param_strs) - 1))


def _method_stub(cls: type, method_name: str, raw: Any, method_info: FunctionInfo | None, ctx: StubContext,
                 indent: str, class_info: ClassInfo | None, is_abstract: bool) -> str:
    """The stub of a plain, class or static method from its live object and harvested *method_info*."""
    adopt_wrapped(raw, method_info, ctx)
    implicit = method_name in IMPLICIT_CLASSMETHODS
    is_cls = isinstance(raw, classmethod) or implicit
    is_sta = isinstance(raw, staticmethod) and not implicit
    lines: list[str] = _source_decorators(method_info, indent, METHOD_OUTER_DECORATORS, ctx)
    if is_cls and not implicit:
        lines.append(f"{indent}@{written_decorator('classmethod', ctx)}")
    elif is_sta:
        lines.append(f"{indent}@{written_decorator('staticmethod', ctx)}")
    if is_abstract:
        lines.append(f"{indent}@{written_decorator('abstractmethod', ctx)}")
    lines.extend(_source_decorators(method_info, indent, METHOD_INNER_DECORATORS, ctx))

    is_agen = is_async_generator(raw)
    keyword = "async def" if is_async_callable(raw) else "def"
    body = "..."
    if getattr(ctx.config, "include_docstrings", False):
        body = make_docstring_body(unwrap_callable(raw), indent + "    ")
    sig_text = signature_hint(raw, method_info)
    hinted = hinted_def(indent, keyword, method_name, sig_text, ctx, body) if sig_text else None
    if hinted is not None:
        return "\n".join(lines + hinted)

    forwarded = forwarded_overloads(cls, method_name, method_info, ctx, indent)
    if forwarded is not None:
        return "\n".join(lines + forwarded)
    owner_info = class_info if class_info is not None else class_info_of(cls, ctx)
    if not is_sta and owner_info is not None:
        receiver = "cls" if is_cls else "self"
        py_overloads = forwarded_python_overloads(method_info, ctx, indent, owner_info, receiver, keyword)
        if py_overloads is not None:
            return "\n".join(under_each_overload(lines, py_overloads))

    params_with_hints = with_reads(_method_params(cls, method_name, ctx, method_info), method_info)
    if not params_with_hints:
        params_with_hints = protocol_params(method_name)
    receiver = _receiver_name(raw, "cls" if is_cls else "self")
    if not is_sta:
        params_with_hints = [(p, h) for p, h in params_with_hints if p.name != receiver]
    warn_dynamic_kwargs(f"{cls.__name__}.{method_name}", params_with_hints, method_info, ctx)
    note_compiled_overloads(
        f"{cls.__name__}.{method_name}", params_with_hints,
        forwarding_callees(method_info, ctx.module_namespace, cls, method_name), ctx,
    )
    params_with_hints = with_separators(params_with_hints)

    ret_str = hint_text(raw, "return", ctx)
    if not ret_str and method_info is not None and method_info.raw_return_annotation:
        ret_str = return_text(method_info.raw_return_annotation, ctx)
    documented = documented_types(unwrap_descriptor(raw), method_info, ctx)
    inherited = live_inherited(cls, method_name, ctx)
    ret_str = returns_hint(raw, method_info) or decorated_return(method_info, ctx, method=not is_sta) or ret_str
    if not ret_str and not documented.returns and inherited is not None:
        ret_str = accept(inherited.returns(), ctx) or ""
    ret_str = ret_str or structural_return(method_info) or (
        ASYNC_ITERATOR_RETURN if is_agen else dunder_return(method_name, ctx)
    ) or inferred_return_text(method_info, ctx, cls.__qualname__ if "<locals>" not in cls.__qualname__ else cls.__name__)

    raw_anns = method_info.raw_arg_annotations if method_info is not None else {}

    ret_str = ret_str or documented.returns or ""
    ds_types = dict(documented.params)
    ds_types = with_callee_types(params_with_hints, raw, method_info, ds_types, ctx, cls, method_name)
    own = _own_kinds(raw)

    _note_unannotated(cls, method_name, params_with_hints, raw_anns, ds_types, unwrap_descriptor(raw), method_info, ctx)

    self_prefix = [] if is_sta else [_receiver(raw, method_info, receiver, ctx)]
    protocol = dunder_param_types(method_name, [p for p, _ in params_with_hints])
    param_strs = self_prefix + render_params(params_with_hints, lambda p, h: format_param(
        p, h, ctx,
        raw_ann_override=raw_anns.get(raw_key(p)),
        docstring_type=ds_types.get(p.name) if ds_types else None,
        inferred_type=default_type(p, ds_types, unwrap_descriptor(raw), method_info, ctx) or protocol.get(p.name),
        inherited=_inherited_param(inherited, p, h, own, raw_anns, ds_types),
    ))
    ret_part = f" -> {rebind(ret_str, ctx)}" if ret_str else ""
    fn = unwrap_callable(unwrap_descriptor(raw))
    doc = forwarded_docstring(getattr(fn, "__doc__", None), params_with_hints, own_param_names(fn, method_info),
                              param_strs, ctx, cls, method_name)
    if doc is not None:
        body = docstring_block(doc, indent + "    ")
    n_params = len(param_strs) - len(self_prefix)
    lines.extend(format_def(indent, keyword, generic_name(method_name, method_info, ctx), param_strs, ret_part, n_params, body,
                            type_ignore=_type_ignore(cls, method_name, method_info)))
    return "\n".join(lines)
