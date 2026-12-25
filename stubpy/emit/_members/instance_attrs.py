"""
Class-body lines for attributes the class body does not declare: ``self.x`` assignments, ``__slots__``, descriptors.
"""
from __future__ import annotations

import ast

from stubpy._names import hidden
from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo
from stubpy.resolve.static import ClassRef, SourceModule, generic_params, static_mro
from stubpy.state.context import StubContext

from .._source.static import bind_names, names_in, resolver_of
from ..annotations.source import declared_type, signature_text
from ..typetext import MemberKind, written_type
from .declarable_names import bare_final_default, declarable

_GENERIC_BASES: frozenset[str] = frozenset({"Generic", "Protocol", "typing.Generic", "typing.Protocol"})


def get_type(info: ClassInfo) -> str | None:
    """Return what ``__get__`` gives on an instance: the overload whose ``obj`` is not ``None``, else its return."""
    gets: list[FunctionInfo] = [m for m in info.methods if m.name == "__get__"]
    variants = [m for m in gets if m.is_overload] or gets
    for m in variants:
        obj = m.raw_params[1].annotation_str if len(m.raw_params) > 1 else None
        if obj not in ("None", "type[None]") and m.raw_return_annotation:
            return m.raw_return_annotation
    return None


def set_type(info: ClassInfo) -> str | None:
    """Return the type ``__set__`` accepts, ``""`` when its value is unannotated, ``None`` without ``__set__``."""
    sets = [m for m in info.methods if m.name == "__set__" and not m.is_overload]
    if not sets:
        return None
    raw = sets[-1].raw_params
    return (raw[2].annotation_str or "") if len(raw) > 2 else ""


def type_params(ref: ClassRef) -> list[str]:
    """Return the type parameters of a generic class, from ``Generic[...]`` or PEP 695 brackets."""
    for base in ref.info.bases:
        head, _, rest = base.partition("[")
        if head.strip() in _GENERIC_BASES and rest:
            return [p.strip().lstrip("*") for p in rest.rstrip("]").split(",")]
    return [p.split(":")[0].split("=")[0].strip().lstrip("*") for p in ref.info.type_params]


_TYPE_VAR_KINDS = frozenset({"TypeVar", "ParamSpec", "TypeVarTuple"})


def _unbound(name: str, kinds: dict[str, str], info: ClassInfo) -> str:
    """What an unresolved type parameter becomes: ``...`` for a ParamSpec (``Callable[..., R]``), else ``Any``."""
    spec = kinds.get(name) == "ParamSpec" or any(p.startswith(f"**{name}") for p in info.type_params)
    return "..." if spec else "Any"


def typevar_kind(module: SourceModule, name: str, ctx: StubContext, depth: int = 0) -> str | None:
    """``TypeVar`` / ``ParamSpec`` / ``TypeVarTuple`` for *name* in *module*, following imports (``from ._typing import P``)."""
    decl = next((t for t in module.symbols.typevar_decls if t.name == name), None)
    if decl is not None:
        return decl.kind
    imp = next((i for i in reversed(module.symbols.imports) if i.local == name and i.name != "*"), None)
    if imp is None or imp.module is None or depth > 8:
        return None
    there = ctx.source_index.import_from(module, imp.module) if ctx.source_index is not None else None
    return typevar_kind(there, imp.name, ctx, depth + 1) if there is not None else None


def _class_bound(info: ClassInfo, module: SourceModule) -> set[str]:
    """The type variables *info* binds: its ``Generic`` / ``Protocol`` / PEP 695 parameters and those its
    subscripted bases name (``class C(Box[T])``)."""
    bound = set(generic_params(ClassRef(module, info)))
    for base in info.bases:
        if "[" in base:
            bound.update(names_in(base.partition("[")[2].rpartition("]")[0]) or ())
    return bound


def free_typevars_as_any(text: str, info: ClassInfo, ctx: StubContext) -> str:
    """*text* with the type variables *info* does not bind replaced: ``Any``, or ``...`` for a ParamSpec (all of
    *text* is ``Any`` for a TypeVarTuple).

    An instance attribute typed from a method's parameter (``self.box = box`` with ``box: Box[T]``) names the
    method's type variable, which a class-level declaration cannot.
    """
    module = ctx.source_module
    names = names_in(text) if module is not None else None
    if not names:
        return text
    bound = _class_bound(info, module)
    own = {p.split(":")[0].split("=")[0].strip().lstrip("*"): p for m in info.methods for p in m.type_params}
    namespace = ctx.module_namespace or {}
    kinds: dict[str, str] = {}
    for name in set(names) - bound:
        if name in own:
            kinds[name] = "ParamSpec" if own[name].startswith("**") else "TypeVar"
        elif name in namespace:
            if type(namespace[name]).__name__ in _TYPE_VAR_KINDS:
                kinds[name] = type(namespace[name]).__name__
        else:
            kind = typevar_kind(module, name, ctx)
            if kind in _TYPE_VAR_KINDS:
                kinds[name] = kind
    if not kinds:
        return text
    if "TypeVarTuple" in kinds.values():
        return "Any"
    found = _substitute(text, {n: "..." if k == "ParamSpec" else "Any" for n, k in kinds.items()})
    return found if found is not None else text


def _substitute(text: str, mapping: dict[str, str]) -> str | None:
    """Replace the names in *mapping* inside the type expression *text*."""
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return None

    class _Swap(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.AST:
            return ast.parse(mapping[node.id], mode="eval").body if node.id in mapping else node

    return ast.unparse(_Swap().visit(tree))


_DESCRIPTOR_METHODS = frozenset({"__get__", "__set__", "__delete__"})
_RENAMING = frozenset({"__set_name__"})


def _is_descriptor(ref: ClassRef, ctx: StubContext) -> bool:
    """True when the class or a known ancestor defines ``__get__``, ``__set__`` or ``__delete__``: the attribute is
    then whatever the descriptor makes of it, not an instance of the class."""
    return _defines(ref, _DESCRIPTOR_METHODS, ctx)


def _defines(ref: ClassRef, names: frozenset[str], ctx: StubContext) -> bool:
    mro = static_mro(resolver_of(ctx.source_index).names, ref)
    return any(isinstance(k, ClassRef) and any(m.name in names for m in k.info.methods) for k in mro)


def _descriptor_type(module: SourceModule, value: str, ctx: StubContext) -> str | None:
    """Return the instance type of ``Desc(...)`` / ``Desc[T](...)``, with type arguments substituted; the class
    itself for a module class that is no descriptor.

    When ``__set__`` accepts another type than ``__get__`` returns, the descriptor itself (``Desc[T]``): type checkers
    read and assign through it, and its class access stays the descriptor.
    """
    try:
        node = ast.parse(value, mode="eval").body
    except SyntaxError:
        return None
    if not isinstance(node, ast.Call):
        return None
    func, args = node.func, []
    if isinstance(func, ast.Subscript):
        args = [ast.unparse(e) for e in (func.slice.elts if isinstance(func.slice, ast.Tuple) else [func.slice])]
        func = func.value
    ref = resolver_of(ctx.source_index).names.expression(module, ast.unparse(func), None)
    if not isinstance(ref, ClassRef):
        return None
    found = get_type(ref.info)
    if found is None:  # an instance of a class of this module (``plain = Slot()``), as its module level writes it
        local = ref.module is module and ref.info in module.symbols.classes
        if not local or _is_descriptor(ref, ctx):
            return None
        if _defines(ref, _RENAMING, ctx):
            return "Any"  # ``__set_name__`` may put another value on the class (matplotlib's _axis_method_wrapper)
        return ast.unparse(node.func)
    params = type_params(ref)
    if params and not args:
        args = _constructor_args(node, ref, params, module, ctx)
    kinds = {t.name: t.kind for t in ref.module.symbols.typevar_decls}
    mapping = {p: (args[i] if i < len(args) else _unbound(p, kinds, ref.info)) for i, p in enumerate(params)}
    mapping.update({name: _unbound(name, kinds, ref.info) for name in names_in(found) or []
                    if name not in mapping and kinds.get(name) in _TYPE_VAR_KINDS})  # __get__'s own TypeVars
    found = _substitute(found, mapping) if mapping else found
    accepted = set_type(ref.info)
    if found is not None and accepted is not None and not _same(found, _substitute(accepted, mapping) or ""):
        head = ast.unparse(func)
        return f"{head}[{', '.join(args)}]" if args and len(args) == len(params) else head
    if found is None or ref.module is module:
        return found
    names = [n for n in names_in(found) or [] if n not in names_in(" | ".join(args) or "None")]
    return found if bind_names(names, ref.module, ctx) else None


def _same(left: str, right: str) -> bool:
    try:
        return ast.dump(ast.parse(left, mode="eval")) == ast.dump(ast.parse(right, mode="eval"))
    except SyntaxError:
        return False


def _constructor_args(call: ast.Call, ref: ClassRef, params: list[str], module: SourceModule,
                      ctx: StubContext) -> list[str]:
    """The type arguments ``Desc(...)`` implies through ``__init__`` parameters annotated with a bare type parameter;
    ``[]`` unless every one is known (a literal, or a call of a class)."""
    inits = [m for m in ref.info.methods if m.name == "__init__" and not m.is_overload]
    if not inits:
        return []
    raw = inits[-1].raw_params[1:]
    passed: dict[str, ast.expr] = {p.name: a for p, a in zip(raw, call.args, strict=False) if p.kind != "VAR_POSITIONAL"}
    passed.update({k.arg: k.value for k in call.keywords if k.arg is not None})
    found: dict[str, str] = {}
    for p in raw:
        if p.annotation_str in params and p.name in passed:
            text = _value_type(passed[p.name], module, ctx)
            if text is not None:
                found.setdefault(p.annotation_str, text)
    return [found[p] for p in params] if all(p in found for p in params) else []


def _value_type(node: ast.expr, module: SourceModule, ctx: StubContext) -> str | None:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float, complex, str, bytes, bool):
        return type(node.value).__name__
    if isinstance(node, ast.Call):
        func = ast.unparse(node.func)
        if isinstance(resolver_of(ctx.source_index).names.expression(module, func, None), ClassRef):
            return func
    return None


def descriptor_types(info: ClassInfo, ctx: StubContext) -> dict[str, str]:
    """Map class attributes assigned a descriptor instance (``d = Desc()``) to the type ``Desc.__get__`` returns, or
    to the descriptor when ``Desc.__set__`` accepts another type; an instance of another class of the module to that
    class (``box = Slot[int]()``)."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None:
        return {}
    out: dict[str, str] = {}
    for attr in info.attributes:
        if attr.annotation_str is not None or not (attr.value_repr or "").endswith(")"):
            continue
        found = _descriptor_type(module, attr.value_repr, ctx)
        if found is not None:
            out[attr.name] = found
    return out


def _inherited_names(info: ClassInfo, ctx: StubContext) -> set[str]:
    """Return the members the known ancestors of *info* declare."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None:
        return set()
    names: set[str] = set()
    for klass in static_mro(resolver_of(index).names, ClassRef(module, info))[1:]:
        if isinstance(klass, ClassRef):
            ki = klass.info
            names |= {m.name for m in ki.methods} | {a.name for a in ki.attributes}
            names |= {a.name for a in ki.instance_attributes} | set(ki.slots)
    return names


def _inherited_properties(info: ClassInfo, ctx: StubContext) -> set[str]:
    """The properties the known ancestors of *info* define: ``self.name = v`` calls their setter, it declares
    nothing."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None:
        return set()
    return {m.name for klass in static_mro(resolver_of(index).names, ClassRef(module, info))[1:]
            if isinstance(klass, ClassRef) for m in klass.info.methods
            if any(d.rpartition(".")[2] == "property" or d.endswith((".setter", ".deleter")) for d in m.decorators)}


def declared_names(lines: list[str], info: ClassInfo | None) -> set[str]:
    """Return the names *lines* declare plus the class's methods, nested classes and non-descriptor attributes."""
    names = {line.strip().split(":")[0].split("=")[0].strip() for line in lines}
    if info is not None:
        names |= {m.name for m in info.methods} | {c.name for c in info.classes}
    return names


def source_attribute_lines(info: ClassInfo | None, declared: set[str], ctx: StubContext,
                           indent: str = "    ") -> list[str]:
    """Return ``name: T`` lines for descriptors, instance attributes and ``__slots__`` not in *declared*.

    An instance attribute whose type is unknown is typed ``Any``, unless an ancestor already declares it.
    """
    if info is None:
        return []
    lines: list[str] = []
    seen = set(declared)

    def add(name: str, text: str, *, written: bool = False, structural: bool = False) -> None:
        if name in seen or not declarable(name) or (hidden(name, ctx.config) and not structural):
            return
        seen.add(name)
        if written:
            text = declared_type(signature_text(MemberKind.ATTRIBUTE, text, ctx.module_namespace or None, ctx), ctx)
        else:
            text = declared_type(written_type(MemberKind.ATTRIBUTE, text, ctx), ctx)
        lines.append(f"{indent}{name}: {text}{bare_final_default(text)}")  # self.x: Final = v needs its = ...

    for name, text in descriptor_types(info, ctx).items():
        add(name, text)
    untyped = [a for a in info.instance_attributes if a.annotation_str is None]
    inherited = (_inherited_names(info, ctx) | {a.name for a in info.attributes}) if untyped else set()
    properties = _inherited_properties(info, ctx) if info.instance_attributes else set()
    for attr in info.instance_attributes:
        if attr.name in properties:
            continue
        if attr.annotation_str is not None or attr.name not in inherited:
            text = free_typevars_as_any(attr.annotation_str, info, ctx) if attr.annotation_str else "Any"
            add(attr.name, text, written=attr.annotation_str is not None)
    for name in info.slots:
        add(name, "Any")
    defined = {a.name for a in info.instance_attributes} | {m.name for m in info.methods}
    for name, text in (_protocol_annotations(info, ctx) if defined else {}).items():
        if name in defined:  # the protocol only annotates it: an explicit subclass that implements it declares it
            if hidden(name, ctx.config):
                seen.discard(name)  # a private method is not written, so it declares nothing
            add(name, text, written=text != "Any", structural=True)
    return lines


def _protocol_annotations(info: ClassInfo, ctx: StubContext) -> dict[str, str]:
    """``{name: annotation}`` the Protocol ancestors of *info* declare without a value, private names included.

    The annotation is kept when the protocol is in this module, else ``Any``.
    """
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None:
        return {}
    found: dict[str, str] = {}
    for klass in static_mro(resolver_of(index).names, ClassRef(module, info))[1:]:
        if not isinstance(klass, ClassRef) or not any(b.partition("[")[0].rpartition(".")[2] == "Protocol"
                                                      for b in klass.info.bases):
            continue
        local = klass.module.path == module.path
        for attr in klass.info.attributes:
            if attr.annotation_str is not None and attr.value_repr is None:
                found.setdefault(attr.name, attr.annotation_str if local else "Any")
    return found
