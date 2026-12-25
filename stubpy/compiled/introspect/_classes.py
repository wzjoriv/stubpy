"""
Compiled classes as harvest :class:`ClassInfo`: constructors, methods, properties, enums, constants.
"""
from __future__ import annotations

import collections
import enum
import inspect
import sys
import types
from typing import Any

from stubpy._constants import POS_KW
from stubpy._names import declared_dunder, is_dunder, is_private_name
from stubpy.analysis.harvest.models import ClassInfo, FunctionInfo, VariableInfo
from stubpy.compiled._constants import BINDING_ROOT_MODULES, COMPILED_ENUM_INTERNALS, COMPILED_SKIP_MEMBERS
from stubpy.state.diagnostics import Stage

from ..detect import SLOT_WRAPPER_TYPES
from ..pyx import merge_signature
from ..signatures import Param, Signature, class_signatures, signatures_of, strip_signature_lines
from ._doc_types import doc_type
from ._functions import (
    Scope,
    accessor_signature,
    callable_infos,
    generic_signature,
    info_from_signature,
    inspect_kind,
    is_hint_ignored,
    use_hand_params,
)
from ._values import is_writable, value_type

_SLOT_TYPES = SLOT_WRAPPER_TYPES
_DESCRIPTOR_TYPES = (property, types.GetSetDescriptorType, types.MemberDescriptorType)
_NAMEDTUPLE_MEMBERS = frozenset(vars(collections.namedtuple("_Probe", "")))


def _enum_base(cls: type) -> str | None:
    """The ``enum`` base name of a real :class:`enum.Enum` subclass (nanobind 2 enums)."""
    if not issubclass(cls, enum.Enum):
        return None
    for base in ("IntFlag", "Flag", "IntEnum", "StrEnum"):
        found = getattr(enum, base, None)
        if found is not None and issubclass(cls, found):
            return base
    return "Enum"


def _is_pybind_enum(cls: type) -> bool:
    return "__members__" in vars(cls) and not issubclass(cls, enum.Enum)


def _binding_without_constructor(cls: type) -> bool:
    """True for a pybind11 / nanobind class: with no ``py::init`` it cannot be built from Python."""
    return type(cls).__module__ in BINDING_ROOT_MODULES or any(b.__module__ in BINDING_ROOT_MODULES for b in cls.__mro__)


def _constructor(cls: type, scope: Scope, label: str) -> list[FunctionInfo]:
    """``__init__`` from a binding ``__init__`` with signatures, else from the class's own signature text."""
    own = vars(cls)
    init = own.get("__init__")
    if init is not None and not isinstance(init, _SLOT_TYPES) and not inspect.isfunction(init) and signatures_of(
            init, "__init__"):
        infos = callable_infos("__init__", init, scope, owner=cls, receiver="self", label=f"{label}.__init__")
        for info in infos:
            info.raw_return_annotation = "None"
        return infos
    sigs = class_signatures(cls)
    source = scope.pyx.get(f"{label}.__init__")
    if source is not None:
        sigs = [merge_signature(sigs[0], source[0])] if len(sigs) == 1 else sigs or [
            Signature(tuple(p for p in source[0].params if p.name != "self"), None)]
    if not sigs and f"{label}.__init__" in scope.hand_signatures:
        sigs = [scope.hand_signatures[f"{label}.__init__"]]
    if sigs:
        overloaded = len(sigs) > 1
        infos = [info_from_signature("__init__", s, scope, receiver="self", returns="None",
                                     decorators=["overload"] if overloaded else []) for s in sigs]
        for info in infos:
            info.is_overload = overloaded
            if not overloaded:
                use_hand_params(info, f"{label}.__init__", scope, receiver="self")
        return infos
    if ("__init__" in own or "__new__" in own) and not _binding_without_constructor(cls):
        scope.diagnostics.info(
            Stage.SYMBOL_TABLE, f"{label}.__init__",
            "No constructor signature found; stubbed as (*args: Any, **kwargs: Any)",
        )
        return [info_from_signature("__init__", generic_signature(), scope, receiver="self", returns="None")]
    return []


def _property(name: str, descriptor: Any, cls: type, scope: Scope) -> list[FunctionInfo]:
    """``@property`` plus ``@name.setter`` when the descriptor is writable."""
    getter = accessor_signature(getattr(descriptor, "fget", None))
    returns = (getter.returns if getter is not None else None) or doc_type(name, getattr(descriptor, "__doc__", None))
    ret = (scope.mapper(returns) if returns else None) or scope.hand_type(f"{cls.__qualname__}.{name}")
    doc = getattr(descriptor, "__doc__", None) if scope.include_docstrings else None
    if not isinstance(doc, str) or doc.lstrip().startswith((f"{name}(", "(")):
        doc = None
    infos = [info_from_signature(name, Signature(()), scope, receiver="self", decorators=["property"],
                                 returns=ret, docstring=doc or None)]
    if is_writable(cls, descriptor):
        setter = accessor_signature(getattr(descriptor, "fset", None))
        value = setter.params[1].annotation if setter is not None and len(setter.params) > 1 else None
        sig = Signature((Param("value", POS_KW, value),), "None")
        info = info_from_signature(name, sig, scope, receiver="self", decorators=[f"{name}.setter"], returns="None")
        if not info.raw_params[1].annotation_str and ret:
            info.raw_params[1].annotation_str = ret
            info.raw_arg_annotations["value"] = ret
        infos.append(info)
    return infos


def _enum_info(cls: type, base: str, scope: Scope, lineno: int) -> ClassInfo:
    members = [VariableInfo(n, 0, value_repr=repr(m.value)) for n, m in cls.__members__.items()]
    own_doc = _own_doc(cls)
    doc = own_doc if scope.include_docstrings and own_doc != "An enumeration." else None
    return ClassInfo(cls.__name__, lineno, bases=[base], attributes=members, docstring=doc)


def _own_doc(cls: type) -> str | None:
    """The class docstring when it is a string; ``None`` for a descriptor ``__doc__`` or one that raises."""
    try:
        doc = cls.__doc__
    except Exception:
        return None
    return doc if isinstance(doc, str) else None


def _visible(name: str, scope: Scope) -> bool:
    if name in COMPILED_SKIP_MEMBERS:
        return False
    if is_dunder(name):
        return declared_dunder(name)
    return scope.include_private or not is_private_name(name)


def class_info(cls: type, scope: Scope, lineno: int, label: str | None = None) -> ClassInfo:
    """Build the :class:`ClassInfo` of a compiled class, nested classes included."""
    label = label or cls.__name__
    base = _enum_base(cls)
    if base is not None:
        return _enum_info(cls, base, scope, lineno)
    pybind_enum = _is_pybind_enum(cls)
    info = ClassInfo(cls.__name__, lineno, bases=_bases(cls, scope))
    homeless = _homeless_ancestors(cls, scope)
    generated = next((c for c in (cls, *homeless) if tuple in c.__bases__ and _is_namedtuple(c)), None)
    fields: tuple[str, ...] = generated._fields if generated is not None else ()  # type: ignore[attr-defined]
    info.attributes.extend(VariableInfo(f, 0, annotation_str="Any") for f in fields)
    own_doc = _own_doc(cls)
    if scope.include_docstrings and own_doc:
        info.docstring = strip_signature_lines(cls.__name__, _enum_doc(own_doc) if pybind_enum else own_doc)
    if generated is None or cls.__new__ is not generated.__new__:  # NamedTuple declares the generated one
        info.methods.extend(_constructor(cls, scope, label))
    skip = {"__init__", "__new__"} | ({"__class_getitem__"} if _runtime_generic(cls) else set())  # Generic subscripts
    if generated is cls:
        skip |= _NAMEDTUPLE_MEMBERS | set(fields)
    members = {k: v for base in reversed(homeless) if not _is_namedtuple(base) for k, v in vars(base).items()}
    for name, raw in list({**members, **vars(cls)}.items()):
        if name in skip or not _visible(name, scope) or is_hint_ignored(raw):
            continue
        if pybind_enum and name in COMPILED_ENUM_INTERNALS - {"name", "value"}:
            continue
        if isinstance(raw, type):
            if raw.__qualname__ == f"{cls.__qualname__}.{name}":
                info.classes.append(class_info(raw, scope, 0, f"{label}.{name}"))
            continue
        if isinstance(raw, cls):
            info.attributes.append(VariableInfo(name, 0, annotation_str=f"ClassVar[{cls.__name__}]"))
        elif isinstance(raw, _DESCRIPTOR_TYPES):
            info.methods.extend(_property(name, raw, cls, scope))
        elif callable(raw) or isinstance(raw, (staticmethod, classmethod)):
            info.methods.extend(_method(name, raw, cls, scope, f"{label}.{name}"))
        elif not isinstance(raw, types.ModuleType):
            ann = value_type(raw, scope.mapper, {cls: cls.__name__})
            info.attributes.append(VariableInfo(name, 0, annotation_str=f"ClassVar[{ann}]"))
    return info


def _method(name: str, raw: Any, cls: type, scope: Scope, label: str) -> list[FunctionInfo]:
    kind = inspect_kind(raw)
    func = raw.__func__ if isinstance(raw, (staticmethod, classmethod)) else raw
    if kind == "static":
        return callable_infos(name, func, scope, decorators=["staticmethod"], label=label)
    if kind == "class":
        return callable_infos(name, func, scope, owner=cls, receiver="cls", decorators=["classmethod"], label=label)
    return callable_infos(name, func, scope, owner=cls, receiver="self", label=label)


def resolves_at_home(cls: type) -> bool:
    """True unless *cls* is missing from the loaded module its ``__module__`` names, at its ``__qualname__``.

    A ``namedtuple`` built in a Cython module claims ``_frozen_importlib``, where no such name exists.
    """
    found: Any = sys.modules.get(cls.__module__)
    if found is None or cls.__module__ == "builtins":
        return True
    for part in cls.__qualname__.split("."):
        found = getattr(found, part, None)
    return found is cls


def _is_namedtuple(cls: type) -> bool:
    return issubclass(cls, tuple) and hasattr(cls, "_fields") and hasattr(cls, "_asdict")


def homeless_namedtuple(cls: type) -> bool:
    """True for a ``namedtuple`` its claimed module does not hold: built by the module that binds it, with no
    source elsewhere, so that module's stub defines it."""
    return _is_namedtuple(cls) and tuple in cls.__bases__ and not resolves_at_home(cls)


def _homeless(base: type, scope: Scope) -> bool:
    """True for a base no stub can name: its home does not hold it and this module's stub defines no class for it."""
    if resolves_at_home(base):
        return False
    defined = homeless_namedtuple(base) and scope.mapper.namespace.get(base.__name__) is base
    return not (defined and (scope.include_private or not base.__name__.startswith("_")))


def _homeless_ancestors(cls: type, scope: Scope) -> list[type]:
    """The unnameable bases :func:`_bases` replaces by their own bases, nearest first; the stub inlines their members."""
    found: list[type] = []
    pending = list(cls.__bases__)
    while pending:
        base = pending.pop(0)
        if base is not object and base not in found and _homeless(base, scope):
            found.append(base)
            pending.extend(() if _is_namedtuple(base) else base.__bases__)
    return found


def _hand_bases(cls: type, scope: Scope) -> list[str] | None:
    """The bases the hand-written stub gives *cls*, mapped; ``None`` when it does not declare the class or a base
    does not map."""
    texts = scope.hand_bases.get(cls.__qualname__)
    if texts is None:
        return None
    mapped = [scope.mapper(t) for t in texts]
    if any(not m or ("Any" in m and "Any" not in t) for m, t in zip(mapped, texts, strict=True)):
        return None
    return [m for m in mapped if m]


def _bases(cls: type, scope: Scope) -> list[str]:
    """Base classes other than ``object`` and the binding's own root types (``pybind11_object``).

    A base this module defines under its own name is written by that name. One no stub can name is replaced by
    its bases (a ``namedtuple`` by ``NamedTuple``, its fields declared on the class). When a hand-written stub
    beside the module declares the class, its bases are used instead, since its member types are written for them.
    """
    written = _hand_bases(cls, scope)
    if written is not None:
        return written
    out = []
    for base in cls.__bases__:
        if base is object or base.__module__ in BINDING_ROOT_MODULES:
            continue
        if base is tuple and _is_namedtuple(cls):
            scope.mapper.imports.setdefault("NamedTuple", "from typing import NamedTuple")
            out.append("NamedTuple")
            continue
        if not resolves_at_home(base):
            if not _homeless(base, scope):
                out.append(_passed_on(base.__name__, base, scope))
            elif _is_namedtuple(base):
                scope.mapper.imports.setdefault("NamedTuple", "from typing import NamedTuple")
                out.append("NamedTuple")
            else:
                out.extend(b for b in _bases(base, scope) if b not in out)
            continue
        if base.__name__ in scope.mapper.own_classes and scope.mapper.namespace.get(base.__name__) is base:
            out.append(_passed_on(base.__name__, base, scope))  # defined here, whatever ``__module__`` it reports
            continue
        mapped = scope.mapper(f"{base.__module__}.{base.__qualname__}") if base.__module__ != "builtins" else base.__name__
        if mapped and mapped != "Any":
            out.append(_passed_on(mapped, base, scope))
    if _runtime_generic(cls):
        scope.variadic_generic = True
        out.append(f"Generic[Unpack[{VARIADIC_PARAMS}]]")
    return out


VARIADIC_PARAMS = "_Ts"


def _passed_on(text: str, base: type, scope: Scope) -> str:
    """*text* naming *base*, subscripted ``[Unpack[_Ts]]`` when *base* is a runtime-generic C type or inherits its
    ``__class_getitem__`` from one: the subclass is subscriptable too (numpy's ``floating`` under ``number``).

    Standard-library classes do not count: typeshed states their parameters, and a subclass of one (a
    ``namedtuple`` under ``tuple``) is not generic in a stub unless it says so."""
    if not any(_runtime_generic(k) and not _stdlib(k) for k in base.__mro__):
        return text
    scope.variadic_generic = True
    return f"{text}[Unpack[{VARIADIC_PARAMS}]]"


def _stdlib(cls: type) -> bool:
    """Whether *cls* is defined by the standard library (``tuple``, ``collections.OrderedDict``)."""
    top = str(getattr(cls, "__module__", "") or "").partition(".")[0]
    return top in sys.stdlib_module_names or top in sys.builtin_module_names


def _runtime_generic(cls: type) -> bool:
    """True for a C type subscriptable at runtime (numpy's ``ndarray[...]``) whose parameters are not visible.

    Such a class is declared ``Generic[Unpack[_Ts]]``: generic, with any number of type arguments.
    """
    if "__class_getitem__" not in vars(cls) or cls.__flags__ & (1 << 9):
        return False
    return not any("__class_getitem__" in vars(base) for base in cls.__mro__[1:])


def _enum_doc(doc: str) -> str:
    """A pybind11 enum docstring without its generated ``Members:`` listing."""
    head, sep, _ = doc.partition("\n\nMembers:")
    return head if sep else doc
