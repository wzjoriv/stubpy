"""
Attribute, enum-member and typed ``attrs`` field lines of a live class.
"""
from __future__ import annotations

import ast
import enum
import functools
import inspect
import textwrap
import types as _builtin_types
from typing import Any

from stubpy._constants import CLASS_MACHINERY
from stubpy._names import declared_dunder, hidden, is_dunder
from stubpy.analysis.harvest.models import ClassInfo
from stubpy.analysis.replaced import replaced_by_instance
from stubpy.analysis.typeexpr import constructed_generic
from stubpy.emit.typetext import Binder, MemberKind, bind_written_name, written_type
from stubpy.resolve import get_own_annotations
from stubpy.state.context import StubContext

from .._nameable import nameable_class
from .._presets.methods import preset_method_lines
from ..annotations import annotation_to_str, render_default
from ..special.detect import is_dataclass
from .ast_attributes import disabled_hash_line
from .attrs import attrs_field_lines as static_attrs_fields
from .declarable_names import declarable

_PLAIN_VALUE_TYPES: tuple[type, ...] = (int, float, complex, str, bytes, bool, list, dict, tuple, set, frozenset,
                                       range, bytearray, slice)


def _declared_in_bases(cls: type, name: str, runtime_only: bool) -> bool:
    """Whether a base of *cls* declares *name*, so its stub's declaration is inherited.

    A base declares a name it annotates (in its source too, when a metaclass drops the runtime annotations),
    and a value it holds when *cls* gained *name* only at runtime or the base belongs to another package
    (whose stub may declare it ``ClassVar``).
    """
    package = cls.__module__.partition(".")[0]
    for base in cls.__mro__[1:-1]:
        if name in get_own_annotations(base) or name in source_annotations(base):
            return True
        if name in vars(base) and (runtime_only or base.__module__.partition(".")[0] != package):
            return True
    return False


def stripped_annotations(info: ClassInfo | None) -> dict[str, str]:
    """The annotations the class body writes, for a class whose metaclass emptied its runtime annotations."""
    return {a.name: a.annotation_str for a in info.attributes if a.annotation_str} if info is not None else {}


@functools.cache
def source_annotations(cls: type) -> frozenset[str]:
    """The names the body of *cls* annotates when its runtime annotations are empty (a metaclass dropped them).

    Examples
    --------
    >>> source_annotations(int)
    frozenset()
    """
    if get_own_annotations(cls) or cls.__module__ == "builtins":
        return frozenset()
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
    except (OSError, TypeError, SyntaxError, IndentationError):
        return frozenset()
    body = tree.body[0].body if tree.body and isinstance(tree.body[0], ast.ClassDef) else []
    return frozenset(node.target.id for node in body
                     if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name))


def live_attribute_lines(cls: type, own_annotations: dict, ctx: StubContext, info: ClassInfo | None,
                     skip: set[str]) -> list[str]:
    """Return ``name: type`` lines for unannotated plain-valued class attributes, and ``__hash__ = None``.

    Instance values are kept when the body assigned them or when the class gained them at runtime
    (``setattr`` in a decorator or after the class).

    A dataclass's ``__hash__ = None`` is only kept when the source wrote it. In an in-place build
    (``ctx.from_build``) only names the body binds are kept, and a decorated method is the build's, not a replacement.
    """
    lines: list[str] = []
    assigned = {a.name for a in info.attributes if a.annotation_str is None} if info is not None else set()
    written = _source_names(info)
    decorated = {m.name: m for m in info.methods if m.decorators} if info is not None else {}
    for name, value in list(cls.__dict__.items()):
        if name == "__hash__" and value is None:
            if name in own_annotations:
                continue
            if not is_dataclass(cls) or (info is not None and any(a.name == "__hash__" for a in info.attributes)):
                lines.append(disabled_hash_line(ctx))
            continue
        if name in own_annotations or name in skip or name in CLASS_MACHINERY or (
                ctx.from_build and info is not None and name not in written):
            continue
        if is_dunder(name):
            if name not in assigned or not declared_dunder(name):  # only one the body writes (``__array_priority__ = 1000``)
                continue
        elif hidden(name, ctx.config):
            continue
        if _declared_in_bases(cls, name, info is not None and name not in written) or not declarable(name):
            continue
        if type(value) in _PLAIN_VALUE_TYPES:
            lines.append(f"    {name}: {type(value).__name__}")
        elif (name in assigned or (info is not None and name not in written)) and _is_instance_value(value):
            lines.append(f"    {name}: {_instance_type(value, name, info, ctx)}")
        elif name in decorated and not ctx.from_build and replaced_by_instance(value) \
                and "<" not in type(value).__qualname__:
            preset = preset_method_lines(cls, value, decorated[name], ctx)
            lines.extend(preset if preset is not None else [f"    {name}: {_replacement_type(cls, value, ctx)}"])
    return lines


def class_vars(lines: list[str], ctx: StubContext) -> list[str]:
    """Wrap ``name: T`` attribute lines in ``ClassVar[T]``, for a class whose annotations are fields.

    On a dataclass or ``dataclass_transform`` class an attribute the body does not annotate is no field, but a plain
    annotation in the stub would make it one (one without a default after defaulted ones is an error).

    Examples
    --------
    >>> class_vars(["    parameters: tuple", "    __hash__: ClassVar[None]"], StubContext())
    ['    parameters: ClassVar[tuple]', '    __hash__: ClassVar[None]']
    """
    out = []
    for line in lines:
        name, sep, text = line.partition(": ")
        if sep and " " not in name.strip() and not text.startswith(("ClassVar[", "typing.ClassVar[")):
            line = f"{name}: {bind_written_name('ClassVar', ctx)}[{text}]"
        out.append(line)
    return out


def _instance_type(value: object, name: str, info: Any, ctx: StubContext) -> str:
    """The class of instance *value*, with the type arguments the body's call gave it (``half = Half[None]()``)."""
    text = annotation_to_str(nameable_class(type(value)), ctx)
    source = next((a.value_repr for a in getattr(info, "attributes", ()) if a.name == name), None)
    generic = constructed_generic(source, text)
    return (written_type(MemberKind.ATTRIBUTE, generic, ctx) if generic else "") or text


def _replacement_type(cls: type, value: object, ctx: StubContext) -> str:
    """The declared type of a method a decorator replaced: its class, or ``Incomplete`` for another module's private class.

    A private class from elsewhere has no name the stub can import (sqlalchemy declares its descriptor as
    ``property`` for type checkers and binds the real class only at runtime).
    """
    kind = type(value)
    if kind.__module__ != cls.__module__ and kind.__name__.startswith("_"):
        Binder(ctx).record_import("Incomplete", "from _typeshed import Incomplete", overwrite=False)
        return "Incomplete"
    return annotation_to_str(kind, ctx)


def _source_names(info: ClassInfo | None) -> set[str]:
    """Every name the class body binds; a value outside this set was set on the class at runtime."""
    if info is None:
        return set()
    groups = (info.attributes, info.methods, info.classes, info.instance_attributes)
    return {item.name for group in groups for item in group}


def _is_instance_value(value: object) -> bool:
    """True for an instance of a non-builtin class that is not a function, class, module or method wrapper.

    Only ``type(value)`` is consulted: ``isinstance`` reads ``__class__``, which lazy proxies (Django's
    ``LazyObject``) answer by setting themselves up.
    """
    kind = nameable_class(type(value))
    if kind is None or any(hasattr(kind, d) for d in ("__get__", "__set__", "__delete__")):
        return False
    return kind.__module__ != "builtins" and not issubclass(kind, (
        type, _builtin_types.ModuleType, _builtin_types.FunctionType, staticmethod, classmethod, property,
        functools.partial))


_TYPED_ENUM_BASES = frozenset({"IntEnum", "StrEnum", "IntFlag", "ReprEnum"})


def mixin_enum_new(cls: type, ctx: StubContext) -> list[str]:
    """``def __new__(cls, value: str) -> Self`` for an enum mixing in a builtin type (``class Kind(str, Enum)``).

    Without it the stub's ``__new__`` is the mixin's (``str(object=...)``), which disagrees with the enum's
    ``__new__(cls, value)``; typeshed declares the same for ``StrEnum`` / ``IntEnum``, so those are skipped.
    """
    own_new = cls.__dict__.get("__new__")
    defined = own_new is not None and own_new is not getattr(enum.Enum, "__new__", None)  # enum sets Enum.__new__
    if defined or any(b.__name__ in _TYPED_ENUM_BASES for b in cls.__mro__[1:]):
        return []
    mixin = next((b for b in cls.__mro__[1:] if b.__module__ == "builtins" and b is not object), None)
    if mixin is None:
        return []
    Binder(ctx).record_import("Self", "from typing_extensions import Self", overwrite=False)
    return [f"    def __new__(cls, value: {mixin.__name__}) -> Self: ..."]


def enum_member_lines(cls: type, ctx: StubContext) -> list[str]:
    """Return ``NAME = value`` per enum member and ``ALIAS = NAME`` per alias."""
    lines: list[str] = []
    for name, member in cls.__members__.items():
        if member.name != name and isinstance(member.name, str):
            lines.append(f"    {name} = {member.name}")
        else:
            lines.append(f"    {name} = {render_default(member._value_, ctx)}")
    return lines


def typed_attrs_fields(lines: list[str], info: Any, ctx: StubContext) -> list[str]:
    """Fill the ``Any`` of runtime ``attrs`` field lines with the type the source harvest infers."""
    if info is None:
        return lines
    inferred = dict(line.strip().split(": ", 1) for line in static_attrs_fields(info, ctx, "    ", set()) if ": " in line)
    out = []
    for line in lines:
        name, _, text = line.strip().partition(": ")
        better = inferred.get(name)
        out.append(f"    {name}: {better}" if text == "Any" and better and better != "Any" else line)
    return out
