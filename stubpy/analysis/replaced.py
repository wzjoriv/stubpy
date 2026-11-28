"""
Names a decorator replaced with an object that neither is nor wraps a function.
"""
from __future__ import annotations

import functools
import inspect
import types
from typing import Any

_WRAPPING_ATTRS = ("__wrapped__", "__signature__", "__func__", "py_func")
_ROUTINE_TYPES = (types.FunctionType, types.MethodType, types.BuiltinFunctionType, types.MethodDescriptorType,
                  types.WrapperDescriptorType, types.MethodWrapperType, types.ClassMethodDescriptorType)
_HANDLED_DESCRIPTORS = (property, classmethod, staticmethod, functools.cached_property)


def replaced_by_instance(obj: Any) -> bool:
    """True when a decorator turned a ``def`` into an object that neither is nor wraps a function.

    The name then holds that object, so a stub declares it as a value of the object's type (``task: Delayed``,
    ``cli: Command``, a method turned into a custom descriptor), which is also what a type checker infers from
    the source.

    Examples
    --------
    >>> import functools
    >>> class Node:
    ...     def __call__(self, *args): ...
    >>> replaced_by_instance(Node()), replaced_by_instance(functools.lru_cache(len)), replaced_by_instance(len)
    (True, False, False)
    """
    if obj is None or isinstance(obj, (type, functools.partial, *_HANDLED_DESCRIPTORS, *_ROUTINE_TYPES)):
        return False
    return all(inspect.getattr_static(obj, a, None) is None for a in _WRAPPING_ATTRS)
