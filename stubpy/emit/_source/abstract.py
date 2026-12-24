"""
Abstract members a class inherits without defining, read from source: such a class names its metaclass in a stub.
"""
from __future__ import annotations

from stubpy.analysis.harvest.models import ClassInfo
from stubpy.resolve.static import ClassRef, static_mro
from stubpy.state.context import StubContext

from .static import resolver_of

_ABC_BASES = frozenset({"ABC", "abc.ABC"})
_ABC_META = frozenset({"ABCMeta", "abc.ABCMeta"})


def abstract_metaclass(ci: ClassInfo, ctx: StubContext) -> str | None:
    """``"ABCMeta"`` when *ci* inherits abstract methods of its known bases it does not define and declares no
    metaclass, under an ``ABC`` / ``ABCMeta`` hierarchy; type checkers report such a class in a stub (a ``.pyi``
    rule only). ``None`` otherwise, and for protocols and hierarchies with another metaclass."""
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or any(b.startswith("metaclass=") or _protocol(b) for b in ci.bases):
        return None
    mro = static_mro(resolver_of(index).names, ClassRef(module, ci))[1:]
    if _leaves_protocol_attributes(ci, mro):
        return "ABCMeta"
    abc = False
    abstract: set[str] = set()
    for klass in reversed(mro):
        if not isinstance(klass, ClassRef):  # a base the source index cannot see (stdlib, third party)
            if _protocol(klass.name):
                return None
            abc = abc or klass.name in _ABC_BASES
            continue
        for base in klass.info.bases:
            keyword, _, value = base.partition("=")
            if keyword == "metaclass":
                if value.strip() not in _ABC_META:
                    return None
                abc = True
            abc = abc or base in _ABC_BASES
        for method in klass.info.methods:
            if any(d.rpartition(".")[2] == "abstractmethod" for d in method.decorators):
                abstract.add(method.name)
            else:
                abstract.discard(method.name)
        abstract -= {a.name for a in klass.info.attributes}
    own = {m.name for m in ci.methods} | {a.name for a in ci.attributes}
    return "ABCMeta" if abc and abstract - own else None


def leaves_protocol_attributes(ci: ClassInfo, ctx: StubContext) -> bool:
    """True when *ci*, not itself a protocol, leaves an attribute a Protocol ancestor only annotates undefined.

    In a stub such a class must name ``ABCMeta`` (its runtime metaclass, typing's ``_ProtocolMeta``, derives from
    it), or type checkers report it has abstract attributes (redis's command mixins and ``_event_dispatcher``).
    """
    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None or any(b.startswith("metaclass=") or _protocol(b) for b in ci.bases):
        return False
    return _leaves_protocol_attributes(ci, static_mro(resolver_of(index).names, ClassRef(module, ci))[1:])


def _leaves_protocol_attributes(ci: ClassInfo, mro: list) -> bool:
    annotated: set[str] = set()
    implemented = _member_names(ci)
    for klass in mro:
        if not isinstance(klass, ClassRef):
            continue
        info = klass.info
        if any(_protocol(b) for b in info.bases):
            annotated |= {a.name for a in info.attributes if a.annotation_str is not None and a.value_repr is None}
            implemented |= {m.name for m in info.methods} | {a.name for a in info.attributes if a.value_repr is not None}
            continue
        if any(b.partition("=")[0] == "metaclass" and b.partition("=")[2].strip() not in _ABC_META
               for b in info.bases):
            return False  # another metaclass: ABCMeta would conflict with it
        implemented |= _member_names(info)
    opaque = [k for k in mro if not isinstance(k, ClassRef)]
    return any(not any(k.defines(name) for k in opaque) for name in annotated - implemented)


def _member_names(ci: ClassInfo) -> set[str]:
    return {m.name for m in ci.methods} | {a.name for a in (*ci.attributes, *ci.instance_attributes)}


def _protocol(base: str) -> bool:
    return base.partition("[")[0].rpartition(".")[2] == "Protocol"
