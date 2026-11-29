"""
Class attributes assigned ``helper(target)`` where *helper* builds a ParamSpec descriptor, stubbed as methods.
"""
from __future__ import annotations

import ast
import dataclasses

from stubpy._names import hidden
from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo, RawParam
from stubpy.resolve.static import ClassRef, FuncRef, SourceModule
from stubpy.state.context import StubContext

from .._members.instance_attrs import get_type, type_params
from .._source.static import bind_names, names_in, resolver_of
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


def _spec_split(text: str | None) -> tuple[str, int] | None:
    """``(P, k)`` for ``Callable[Concatenate[A1, ..., Ak, P], ...]`` (k = 0 for ``Callable[P, ...]``), else None."""
    node = _parse(text)
    if not isinstance(node, ast.Subscript) or _head(node) != "Callable" or len(_args(node)) != 2:
        return None
    first = _args(node)[0]
    if isinstance(first, ast.Name):
        return first.id, 0
    if isinstance(first, ast.Subscript) and _head(first) == "Concatenate" and isinstance(_args(first)[-1], ast.Name):
        inner = _args(first)
        return inner[-1].id, len(inner) - 1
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


def _descriptor(module: SourceModule, func: str, ctx: StubContext) -> tuple[ClassRef, int] | None:
    """The descriptor class *func* builds and how many leading parameters its ParamSpec drops."""
    names = resolver_of(ctx.source_index).names
    ref = names.expression(module, func, None)
    if isinstance(ref, ClassRef):
        init = next((m for m in ref.info.methods if m.name == "__init__" and not m.is_overload), None)
        split = _spec_split(init.raw_params[1].annotation_str) if init and len(init.raw_params) > 1 else None
        params = type_params(ref)
        return (ref, split[1]) if split and split[0] in params and len(params) == 1 else None
    if not isinstance(ref, FuncRef) or ref.owner is not None or not ref.info.raw_params:
        return None
    split = _spec_split(ref.info.raw_params[0].annotation_str)
    ret = _parse(ref.info.raw_return_annotation)
    if split is None or not isinstance(ret, ast.Subscript) or [ast.unparse(a) for a in _args(ret)] != [split[0]]:
        return None
    desc = names.dotted(ref.module, ast.unparse(ret.value))
    return (desc, split[1]) if isinstance(desc, ClassRef) and len(type_params(desc)) == 1 else None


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


def _return_text(desc: ClassRef, get: FunctionInfo, owner: ClassRef, ctx: StubContext) -> str | None:
    node = _parse(get.raw_return_annotation)
    if not isinstance(node, ast.Subscript) or _head(node) != "Callable" or len(_args(node)) != 2:
        return None
    spec, result = (ast.unparse(a) for a in _args(node))
    if [spec] != type_params(desc) or _kind(desc.module, spec, ctx) != "ParamSpec":
        return None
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
        names = names_in(ann)
        ann = ann if names is not None and bind_names(names, there, ctx) else None
    if default is not None:
        try:
            ast.literal_eval(default)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            names = names_in(default)
            default = default if names is not None and bind_names(names, there, ctx, listed=True) else "..."
    return dataclasses.replace(raw, annotation_str=ann, default_repr=default)


def _method(attr_name: str, value: str, owner: ClassRef, ctx: StubContext, indent: str) -> list[str] | None:
    node = _parse(value)
    if not isinstance(node, ast.Call) or len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
        return None
    found = _descriptor(owner.module, ast.unparse(node.func), ctx)
    get = _instance_get(found[0]) if found is not None else None
    target = resolver_of(ctx.source_index).names.expression(owner.module, ast.unparse(node.args[0]), None)
    if get is None or not isinstance(target, FuncRef) or target.owner is not None:
        return None
    desc, drop = found
    raw = list(target.info.raw_params)
    if len(raw) < drop or any(p.kind not in _POSITIONAL for p in raw[:drop]):
        return None
    ret = _return_text(desc, get, owner, ctx)
    if not ret:
        return None
    raw = [_foreign(p, target.module, ctx) for p in raw[drop:]]
    receiver = "POSITIONAL_ONLY" if any(p.kind == "POSITIONAL_ONLY" for p in raw) else "POSITIONAL_OR_KEYWORD"
    method = dataclasses.replace(
        target.info, name=attr_name, decorators=[], raw_params=[RawParam("self", receiver), *raw],
        raw_arg_annotations={p.name: p.annotation_str for p in raw if p.annotation_str is not None},
        raw_arg_inferred_types={}, raw_return_annotation=None, hint_returns=ret, hint_signature=None)
    return emit_method_from_ast(method, ctx, indent)


def preset_assignment_lines(info: ClassInfo | None, declared: set[str], ctx: StubContext,
                            indent: str = "    ") -> dict[str, list[str]]:
    """Method stubs for attributes assigned ``helper(target)`` that build a ParamSpec descriptor.

    *helper* is the descriptor class or a function returning ``D[P]`` from a ``Callable[Concatenate[..., P], ...]``;
    ``D.__get__`` returns ``Callable[P, Y]`` on an instance. The member gets *target*'s parameters after those
    ``Concatenate`` consumes and returns ``Y``, resolved through the class's generic bases. Everything is read
    from source, so *target*'s module need not be importable.
    """
    module, index = ctx.source_module, ctx.source_index
    if info is None or module is None or index is None:
        return {}
    out: dict[str, list[str]] = {}
    for attr in info.attributes:
        if attr.annotation_str is not None or attr.name in declared or not (attr.value_repr or "").endswith(")"):
            continue
        if hidden(attr.name, ctx.config):
            continue
        try:
            lines = _method(attr.name, attr.value_repr, ClassRef(module, info), ctx, indent)
        except (AttributeError, IndexError, ValueError):
            lines = None
        if lines:
            out[attr.name] = lines
    return out
