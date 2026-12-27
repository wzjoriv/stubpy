"""
Private class members the other modules of a run read, so the stub of the class that defines them keeps them.
"""
from __future__ import annotations

import ast
from pathlib import Path

from stubpy._names import member_key
from stubpy.analysis.harvest import ClassInfo
from stubpy.analysis.member_uses import MemberUse, annotated_class
from stubpy.resolve.static import (
    ClassRef,
    InstanceRef,
    Opaque,
    Resolver,
    SourceIndex,
    SourceModule,
    StaticResolver,
    static_mro,
)


def used_members(paths: list[Path], index: SourceIndex) -> dict[Path, set[str]]:
    """Map each module file of *paths* to the :func:`member_key` of each private member another module reads.

    A read counts when its receiver resolves statically to a class of the run (``self`` / ``super()`` in a subclass,
    a module-level class or instance, an annotated parameter or local, an annotated attribute of ``self``); the
    member is kept on the first class of that class's MRO that defines it. Reads in the defining module are left
    out: a type checker reads that module's own source, not its stub.
    """
    if index.resolver is None:
        index.resolver = StaticResolver(index)
    resolver: Resolver = index.resolver.names
    wanted = set(paths)
    mros: dict[int, list[ClassRef | Opaque]] = {}
    found: dict[Path, set[str]] = {}
    for path in paths:
        parsed, module = index.parsed.get(path), index.module_at(path)
        if parsed is None or module is None:
            continue
        for use in getattr(parsed, "member_uses", ()):
            start = _start(use, module, resolver)
            if start is None:
                continue
            owner = _definer(start, use, resolver, mros)
            if owner is not None and owner.module.path != path and owner.module.path in wanted:
                qual = _qualname(owner)
                if qual is not None:
                    found.setdefault(owner.module.path, set()).add(member_key(qual, use.name))
    _overrides(paths, index, resolver, mros, found)
    return found


def _overrides(paths: list[Path], index: SourceIndex, resolver: Resolver,
               mros: dict[int, list[ClassRef | Opaque]], found: dict[Path, set[str]]) -> None:
    """Keep a subclass's own definition of a private member its base keeps: without it the stub shows the
    base's (an abstract method stays abstract, a signature reads as not overridden)."""
    kept = {path: {k.partition(":")[0]: set() for k in keys} for path, keys in found.items()}
    for path, keys in found.items():
        for key in keys:
            owner, _, name = key.partition(":")
            if name:
                kept[path][owner].add(name)
    for path in paths:
        module = index.module_at(path)
        if module is None:
            continue
        pending = [(c, c.name) for c in module.symbols.classes]
        while pending:
            info, qual = pending.pop()
            pending.extend((c, f"{qual}.{c.name}") for c in info.classes)
            start = ClassRef(module, info)
            if id(info) not in mros:
                mros[id(info)] = static_mro(resolver, start)
            own = _defined(info)
            for klass in mros[id(info)][1:]:
                if isinstance(klass, Opaque):
                    break
                base = _qualname(klass)
                for name in kept.get(klass.module.path, {}).get(base or "", ()):
                    if name in own:
                        found.setdefault(path, set()).add(member_key(qual, name))


def _start(use: MemberUse, module: SourceModule, resolver: Resolver) -> ClassRef | None:
    """The class whose MRO the lookup of *use* walks."""
    if use.kind in ("self", "super"):
        return _class_at(module, use.receiver)
    if use.kind == "self_attr":
        qual, _, attr = use.receiver.partition(":")
        cls = _class_at(module, qual)
        return _attribute_class(cls, attr, resolver) if cls is not None else None
    ref = resolver.dotted(module, use.receiver)
    if isinstance(ref, InstanceRef):
        return ref.cls
    return ref if isinstance(ref, ClassRef) else None


def _definer(start: ClassRef, use: MemberUse, resolver: Resolver,
             mros: dict[int, list[ClassRef | Opaque]]) -> ClassRef | None:
    """The first class of *start*'s MRO (past *start* for ``super()``) that defines the member; ``None`` when an
    unknown base comes first, or when the member is a class attribute of a ``NamedTuple`` class: its stub body can
    only declare fields, which may not start with an underscore."""
    key = id(start.info)
    if key not in mros:
        mros[key] = static_mro(resolver, start)
    for klass in mros[key][1:] if use.kind == "super" else mros[key]:
        if isinstance(klass, Opaque):
            return None
        if use.name in _defined(klass.info):
            return None if _tuple_attribute(klass.info, use.name) else klass
    return None


def _defined(info: ClassInfo) -> set[str]:
    return {m.name for m in info.methods} | {a.name for a in (*info.attributes, *info.instance_attributes)} | set(
        info.slots)


def _tuple_attribute(info: ClassInfo, name: str) -> bool:
    return any(b in ("NamedTuple", "typing.NamedTuple") for b in info.bases) and all(
        m.name != name for m in info.methods)


def _attribute_class(cls: ClassRef, attr: str, resolver: Resolver) -> ClassRef | None:
    """The class the annotation of attribute *attr* of *cls* (or an ancestor) names."""
    for klass in static_mro(resolver, cls):
        if isinstance(klass, Opaque):
            return None
        text = next((a.annotation_str for a in (*klass.info.attributes, *klass.info.instance_attributes)
                     if a.name == attr and a.annotation_str), None)
        if text is not None:
            try:
                dotted = annotated_class(ast.parse(text, mode="eval").body)
            except SyntaxError:
                return None
            ref = resolver.dotted(klass.module, dotted) if dotted else None
            return ref if isinstance(ref, ClassRef) else None
    return None


def _class_at(module: SourceModule, qualname: str) -> ClassRef | None:
    """The class of *module* at the dotted *qualname* (``Outer.Inner``)."""
    classes, info = module.symbols.classes, None
    for part in qualname.split("."):
        info = next((c for c in reversed(classes) if c.name == part), None)
        if info is None:
            return None
        classes = info.classes
    return ClassRef(module, info) if info is not None else None


def _qualname(cref: ClassRef) -> str | None:
    pending = [(c, c.name) for c in cref.module.symbols.classes]
    while pending:
        cls, dotted = pending.pop()
        if cls is cref.info:
            return dotted
        pending.extend((c, f"{dotted}.{c.name}") for c in cls.classes)
    return None
