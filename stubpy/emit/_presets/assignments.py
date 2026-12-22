"""
Class attributes and module values assigned ``helper(target)`` where *helper* builds a ParamSpec descriptor or a
callable with an overloaded ``__call__``, or ``staticmethod(fn)`` / ``classmethod(fn)``,
stubbed as methods.
"""
from __future__ import annotations

import ast
import dataclasses
import re

from stubpy._names import hidden
from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo, RawParam
from stubpy.emit.typetext import Binder
from stubpy.resolve.static import ClassRef, FuncRef, SourceModule
from stubpy.state.context import StubContext

from .._members.instance_attrs import get_type, type_params
from .._source.static import bind_names, bound_text, names_in, resolver_of
from ..ast_only import emit_method_from_ast

_POSITIONAL = ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD")


def _parse(text: str | None) -> ast.expr | None:
    try:
        return ast.parse(text, mode="eval").body if text else None
    except SyntaxError:
        return None


def _args(node: ast.Subscript) -> list[ast.expr]:
    return list(node.slice.elts) if isinstance(node.slice, ast.Tuple) else [node.slice]


def _head(node: ast.expr | None) -> str:
    return ast.unparse(node.value if isinstance(node, ast.Subscript) else node).rpartition(".")[2] if node else ""


def _spec_split(text: str | None) -> tuple[str, int, str] | None:
    """``(P, k, R)`` for ``Callable[Concatenate[A1, ..., Ak, P], R]`` (k = 0 for ``Callable[P, R]``), else None."""
    node = _parse(text)
    if not isinstance(node, ast.Subscript) or _head(node) != "Callable" or len(_args(node)) != 2:
        return None
    first, result = _args(node)
    if isinstance(first, ast.Name):
        return first.id, 0, ast.unparse(result)
    if isinstance(first, ast.Subscript) and _head(first) == "Concatenate" and isinstance(_args(first)[-1], ast.Name):
        inner = _args(first)
        return inner[-1].id, len(inner) - 1, ast.unparse(result)
    return None


def _kind(module: SourceModule, name: str, ctx: StubContext, depth: int = 0) -> str | None:
    """``TypeVar`` / ``ParamSpec`` / ``TypeVarTuple`` for *name* in *module*, following imports (``from ._typing import P``)."""
    decl = next((t for t in module.symbols.typevar_decls if t.name == name), None)
    if decl is not None:
        return decl.kind
    imp = next((i for i in reversed(module.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is None or imp.module is None or depth > 8:
        return None
    there = ctx.source_index.import_from(module, imp.module) if ctx.source_index is not None else None
    return _kind(there, imp.name, ctx, depth + 1) if there is not None else None


@dataclasses.dataclass
class _Descriptor:
    """The descriptor class a helper builds: its ParamSpec, the leading parameters that drops, and the type
    parameter bound to the target's return (None when the target's return is not captured)."""
    ref: ClassRef
    drop: int
    spec: str
    result: str | None


def _descriptor(module: SourceModule, func: str, ctx: StubContext) -> _Descriptor | None:
    """The descriptor *func* builds: the class itself, or a function ``(Callable[..P, R]) -> D[P, R]``."""
    names = resolver_of(ctx.source_index).names
    ref = names.expression(module, func, None)
    if isinstance(ref, ClassRef):
        init = next((m for m in ref.info.methods if m.name == "__init__" and not m.is_overload), None)
        split = _spec_split(init.raw_params[1].annotation_str) if init and len(init.raw_params) > 1 else None
        params = type_params(ref)
        if split is None or split[0] not in params or not set(params) <= {split[0], split[2]}:
            return None
        return _Descriptor(ref, split[1], split[0], split[2] if split[2] in params else None)
    if not isinstance(ref, FuncRef) or ref.owner is not None or not ref.info.raw_params:
        return None
    split = _spec_split(ref.info.raw_params[0].annotation_str)
    ret = _parse(ref.info.raw_return_annotation)
    if split is None or not isinstance(ret, ast.Subscript):
        return None
    args = [ast.unparse(a) for a in _args(ret)]
    desc = names.dotted(ref.module, ast.unparse(ret.value))
    if not isinstance(desc, ClassRef) or split[0] not in args or not set(args) <= {split[0], split[2]}:
        return None
    params = type_params(desc)
    if len(params) != len(args) or len(set(args)) != len(args):
        return None
    result = params[args.index(split[2])] if split[2] in args else None
    return _Descriptor(desc, split[1], params[args.index(split[0])], result)


def _instance_get(desc: ClassRef) -> FunctionInfo | None:
    found = get_type(desc.info)
    gets = [m for m in desc.info.methods if m.name == "__get__"]
    return next((m for m in gets if m.raw_return_annotation == found and len(m.raw_params) > 1), None)


def _bound(cref: ClassRef, target: ClassRef, index: int, ctx: StubContext, depth: int = 0) -> str | None:
    """What *cref* passes to the generic *target* at *index* through its bases, as source text."""
    names = resolver_of(ctx.source_index).names
    for text in cref.info.bases if depth < 20 else []:
        node = _parse(text)
        if node is None:
            continue
        args = [ast.unparse(a) for a in _args(node)] if isinstance(node, ast.Subscript) else []
        base = names.dotted(cref.module, ast.unparse(node.value if isinstance(node, ast.Subscript) else node))
        if not isinstance(base, ClassRef):
            continue
        if base.key == target.key:
            return args[index] if index < len(args) else None
        found = _bound(base, target, index, ctx, depth + 1)
        params = type_params(base)
        if found is not None and found in params:
            found = args[params.index(found)] if len(params) == len(args) else None
        if found is not None:
            return found
    return None


def _return_text(found: _Descriptor, get: FunctionInfo, owner: ClassRef, ctx: StubContext) -> str | None:
    """The member's return as source text; ``""`` when it is the target's own return."""
    desc = found.ref
    node = _parse(get.raw_return_annotation)
    if not isinstance(node, ast.Subscript) or _head(node) != "Callable" or len(_args(node)) != 2:
        return None
    spec, result = (ast.unparse(a) for a in _args(node))
    if spec != found.spec or _kind(desc.module, spec, ctx) != "ParamSpec":
        return None
    if result == found.result:
        return ""
    if _kind(desc.module, result, ctx) != "TypeVar":
        names = names_in(result)
        ok = names is not None and (desc.module is ctx.source_module or bind_names(names, desc.module, ctx))
        return result if ok else None
    accessor = _parse(get.raw_params[1].annotation_str)
    if isinstance(accessor, ast.Constant) and isinstance(accessor.value, str):
        accessor = _parse(accessor.value)
    if not isinstance(accessor, ast.Subscript):
        return None
    args = [ast.unparse(a) for a in _args(accessor)]
    generic = resolver_of(ctx.source_index).names.dotted(desc.module, ast.unparse(accessor.value))
    if result not in args or not isinstance(generic, ClassRef):
        return None
    bound = _bound(owner, generic, args.index(result), ctx)
    literal = _parse(bound)
    if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
        return literal.value
    return bound


def _foreign(raw: RawParam, there: SourceModule, ctx: StubContext) -> RawParam:
    """*raw* with annotation and default valid in this stub: names imported, or dropped / ``...``."""
    if there is ctx.source_module:
        return raw
    ann, default = raw.annotation_str, raw.default_repr
    if ann is not None:
        ann = bound_text(ann, there, ctx)
    if default is not None:
        try:
            ast.literal_eval(default)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            names = names_in(default)
            default = default if names is not None and bind_names(names, there, ctx, listed=True) else "..."
    return dataclasses.replace(raw, annotation_str=ann, default_repr=default)


def _owner_name(target: FuncRef, written: str | None, ctx: StubContext) -> str | None:
    """The class *target* is read from, as it binds in the stub."""
    owner = (written or "").rpartition(".")[0] or target.owner.info.name  # type: ignore[union-attr]
    return bound_text(owner, ctx.source_module, ctx) if ctx.source_module is not None else None


def _as_class(variant: FunctionInfo, target: FuncRef, written: str | None,
              ctx: StubContext) -> FunctionInfo | None:
    """Classmethod *variant* with ``Self`` and the type variable of ``cls`` naming the class it is read from."""
    receiver = variant.raw_params[0].annotation_str or ""
    found = re.fullmatch(r"""["']?(?:[Tt]ype\[)(\w+)\]["']?""", receiver)
    names = [r"(?:typing(?:_extensions)?\.)?Self"]
    if found and _kind(target.module, found[1], ctx) == "TypeVar":
        names.append(found[1])
    pattern = re.compile(rf"(?<![\w.])(?:{'|'.join(names)})\b")
    texts = [variant.raw_return_annotation, *(p.annotation_str for p in variant.raw_params[1:])]
    if not any(pattern.search(t) for t in texts if t):
        return variant
    name = _owner_name(target, written, ctx)
    if name is None:
        return None
    raw = [dataclasses.replace(p, annotation_str=pattern.sub(name, p.annotation_str)) if p.annotation_str else p
           for p in variant.raw_params]
    ret = variant.raw_return_annotation
    return dataclasses.replace(variant, raw_params=raw, raw_return_annotation=pattern.sub(name, ret) if ret else ret)


def _as_function(variant: FunctionInfo, target: FuncRef, written: str | None,
                 ctx: StubContext) -> FunctionInfo | None:
    """Instance method *variant* as the plain function it is: an unannotated ``self`` typed as its class."""
    first = variant.raw_params[0]
    if first.annotation_str is not None or first.kind not in _POSITIONAL:
        return variant
    name = _owner_name(target, written, ctx)
    if name is None:
        return None
    return dataclasses.replace(variant, raw_params=[dataclasses.replace(first, annotation_str=name),
                                                    *variant.raw_params[1:]])


def _method_variants(target: FuncRef, written: str | None, ctx: StubContext) -> tuple[list[FunctionInfo], int] | None:
    """The signatures of a method read from its class, and the leading parameters that fills: a static method's
    and an instance method's (its ``self`` an ordinary parameter) none, a class method's its ``cls``."""
    variants, decorators = target.overloads or [target.info], target.info.decorators
    if "staticmethod" in decorators:
        return variants, 0
    if "classmethod" in decorators:
        convert, drop = _as_class, 1
    elif not decorators:
        convert, drop = _as_function, 0
    else:
        return None
    bound = [convert(v, target, written, ctx) if v.raw_params else None for v in variants]
    return None if any(v is None for v in bound) else (bound, drop)  # type: ignore[return-value]


def _variants(target: object, ctx: StubContext, written: str | None = None
              ) -> tuple[list[FunctionInfo], int, str | None] | None:
    """The signatures a call of *target* has (each ``@overload``, else the implementation), how many leading
    parameters the call itself fills (``self`` of a class's ``__init__``), and the return of a class target: as
    *written* in the stubbed module when it binds there, else by its name in its own module."""
    if isinstance(target, FuncRef) and target.owner is None:
        return target.overloads or [target.info], 0, None
    if not isinstance(target, ClassRef):
        return None
    init = resolver_of(ctx.source_index).names.inherited_method(target, "__init__")
    if init is None:
        return None
    name = bound_text(written, ctx.source_module, ctx) if written and ctx.source_module is not None else None
    if name is None:
        name = target.info.name
        if target.module is not ctx.source_module and not bind_names([name], target.module, ctx):
            return None
    return init.overloads or [init.info], 1, name


def _signature(attr_name: str, variant: FunctionInfo, there: SourceModule, drop: int, ret: str | None,
               decorators: list[str], ctx: StubContext, bound: bool = True) -> FunctionInfo | None:
    """*variant* renamed *attr_name* without its first *drop* parameters, returning *ret* (None: its own);
    a ``self`` receiver leads when *bound*, unless *decorators* make it a static or class method."""
    raw = list(variant.raw_params)
    if len(raw) < drop or any(p.kind not in _POSITIONAL for p in raw[:drop]):
        return None
    raw = [_foreign(p, there, ctx) for p in raw[drop:]]
    own = None
    if ret is None and variant.raw_return_annotation is not None:
        own = _foreign(RawParam("return", "POSITIONAL_OR_KEYWORD", variant.raw_return_annotation), there, ctx)
        own = own.annotation_str
    if not bound:
        decorators = [*decorators, "staticmethod"]  # no receiver; the module-level caller drops the line
    if not {"staticmethod", "classmethod"} & set(decorators):
        receiver = "POSITIONAL_ONLY" if any(p.kind == "POSITIONAL_ONLY" for p in raw) else "POSITIONAL_OR_KEYWORD"
        raw = [RawParam("self", receiver), *raw]
    return dataclasses.replace(
        variant, name=attr_name, decorators=decorators, raw_params=raw,
        raw_arg_annotations={p.name: p.annotation_str for p in raw if p.annotation_str is not None},
        raw_arg_inferred_types={}, raw_return_annotation=own, hint_returns=ret, hint_signature=None,
        is_overload=False)


def _expanded(attr_name: str, target: object, drop: int, ret: str | None, decorators: list[str],
              ctx: StubContext, bound: bool = True, written: str | None = None) -> list[FunctionInfo] | None:
    """One signature per variant of *target*, as :func:`_signature` writes it."""
    found = _variants(target, ctx, written)
    if found is None:
        return None
    variants, filled, made = found
    there = target.module  # type: ignore[attr-defined]
    methods = [_signature(attr_name, v, there, drop + filled, ret or made, decorators, ctx, bound) for v in variants]
    return None if any(m is None for m in methods) else methods  # type: ignore[return-value]


def _emit(attr_name: str, methods: list[FunctionInfo] | None, ctx: StubContext, indent: str) -> list[str] | None:
    if not methods:
        return None
    if len(methods) > 1:
        Binder(ctx).record_import("overload", "from typing import overload", overwrite=False)
        methods = [dataclasses.replace(m, decorators=["overload", *m.decorators]) for m in methods]
    return [line for m in methods for line in emit_method_from_ast(m, ctx, indent)]


def _forwards(variant: FunctionInfo, spec: str) -> bool:
    """Whether *variant* is ``(self, *args: P.args, **kwargs: P.kwargs)``."""
    kinds = [(p.kind, p.annotation_str) for p in variant.raw_params[1:]]
    return kinds == [("VAR_POSITIONAL", f"{spec}.args"), ("VAR_KEYWORD", f"{spec}.kwargs")]


def _called(attr_name: str, found: _Descriptor, target: object, written: str | None, bound: bool,
            ctx: StubContext) -> list[FunctionInfo] | None:
    """The signatures of a ``D[P, R]`` value with a ``__call__``: each variant of it, with ``P`` expanded to
    *target* (*written* in the stubbed module) and ``R`` its return; *bound* leads each with ``self``."""
    calls = resolver_of(ctx.source_index).names.inherited_method(found.ref, "__call__")
    if calls is None or found.drop:
        return None
    out: list[FunctionInfo] = []
    for variant in calls.overloads or [calls.info]:
        if _forwards(variant, found.spec):
            expanded = _expanded(attr_name, target, 0, None, [], ctx, bound, written)
            if variant.raw_return_annotation != found.result:
                return None
            if expanded is None:
                return None
            out.extend(expanded)
            continue
        texts = [p.annotation_str or "" for p in variant.raw_params] + [variant.raw_return_annotation or ""]
        if any({found.spec, found.result} & set(names_in(t) or []) for t in texts):
            return None
        method = _signature(attr_name, variant, calls.module, 1, None, [], ctx, bound)
        if method is None:
            return None
        out.append(method)
    return out


def _method(attr_name: str, value: str, module: SourceModule, owner: ClassRef | None, ctx: StubContext,
            indent: str) -> list[str] | None:
    """The stub of ``attr_name = func(target)``: a method of *owner*, or a module function without one.

    ``attr_name = Cls.build`` of a class method is ``staticmethod(Cls.build)``: it is bound to ``Cls``."""
    node = _parse(value)
    bare = isinstance(node, ast.Attribute)
    if isinstance(node, ast.Attribute):
        node = ast.Call(ast.Name("staticmethod"), [node], [])
    if not isinstance(node, ast.Call) or len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
        return None
    names = resolver_of(ctx.source_index).names
    written = ast.unparse(node.args[0]) if module is ctx.source_module else None
    target = names.expression(module, ast.unparse(node.args[0]), None)
    func = ast.unparse(node.func)
    if owner is not None and func in ("staticmethod", "classmethod") and names.dotted(module, func) is None:
        if not isinstance(target, FuncRef) or (bare and "classmethod" not in target.info.decorators):
            return None
        if target.owner is None:
            return _emit(attr_name, _expanded(attr_name, target, 0, None, [func], ctx), ctx, indent)
        found = None if func == "classmethod" else _method_variants(target, written, ctx)
        if found is None:
            return None
        methods = [_signature(attr_name, v, target.module, found[1], None, [func], ctx) for v in found[0]]
        return None if None in methods else _emit(attr_name, methods, ctx, indent)  # type: ignore[arg-type]
    found = _descriptor(module, func, ctx)
    if found is None:
        return None
    get = _instance_get(found.ref)
    if get is None:
        return _emit(attr_name, _called(attr_name, found, target, written, owner is not None, ctx), ctx, indent)
    if owner is None:
        return None
    ret = _return_text(found, get, owner, ctx)
    if ret is None or (ret == "" and isinstance(target, FuncRef) and target.info.raw_return_annotation is None and
                       not target.overloads):
        return None
    return _emit(attr_name, _expanded(attr_name, target, found.drop, ret or None, [], ctx), ctx, indent)


def preset_assignment_lines(info: ClassInfo | None, declared: set[str], ctx: StubContext,
                            indent: str = "    ") -> dict[str, list[str]]:
    """Method stubs for attributes assigned ``helper(target)`` that build a ParamSpec descriptor, or wrap a function.

    ``staticmethod(fn)`` takes a module function, or a method of a class: a class method without its ``cls`` and
    ``Self`` naming that class (as ``alias = Cls.build`` is too), an instance method with ``self`` an ordinary
    parameter. ``classmethod(fn)`` takes a module function.

    *helper* is the descriptor class or a function returning ``D[P]`` / ``D[P, R]`` from a
    ``Callable[Concatenate[..., P], R]``; ``D.__get__`` returns ``Callable[P, Y]`` on an instance. The member gets
    *target*'s parameters after those ``Concatenate`` consumes, one ``@overload`` per variant of *target*, and
    returns ``Y``: *target*'s own return when ``Y`` is ``R``, else resolved through the class's generic bases. A
    class *target* stands for its ``__init__`` and returns the class. A ``D`` without ``__get__`` but with a
    ``__call__`` gives one ``@overload`` per ``__call__`` variant, bound as a method: ``(*args: P.args, **kwargs:
    P.kwargs) -> R`` expands to *target*'s variants. Everything is read from source, so *target*'s module need not
    be importable.
    """
    module, index = ctx.source_module, ctx.source_index
    if info is None or module is None or index is None:
        return {}
    out: dict[str, list[str]] = {}
    for attr in info.attributes:
        if attr.annotation_str is not None or attr.name in declared or not attr.value_repr:
            continue
        if hidden(attr.name, ctx.config):
            continue
        try:
            lines = _method(attr.name, attr.value_repr, module, ClassRef(module, info), ctx, indent)
        except (AttributeError, IndexError, ValueError):
            lines = None
        if lines:
            out[attr.name] = lines
    return out


def called_value_lines(name: str, value: str | None, ctx: StubContext) -> list[str] | None:
    """The ``def`` stub of a module value ``name = helper(target)`` whose *helper* returns a ``D[P, R]`` with a
    ``__call__``: one ``@overload`` per variant, ``P`` and ``R`` solved by *target*; None otherwise."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or not (value or "").endswith(")"):
        return None
    try:
        lines = _method(name, value or "", module, None, ctx, "")
    except (AttributeError, IndexError, ValueError):
        return None
    return [line for line in lines if line != "@staticmethod"] if lines else None
