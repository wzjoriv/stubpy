"""
Recognise compiled modules and compiled callables.
"""
from __future__ import annotations

import inspect
import types
from typing import Any

from stubpy.analysis.loading import is_extension_file

__all__ = [
    "is_compiled_module",
    "is_compiled_callable",
    "has_text_signature",
    "SLOT_WRAPPER_TYPES",
]

SLOT_WRAPPER_TYPES: tuple[type, ...] = tuple(
    t for t in (types.WrapperDescriptorType, types.MethodWrapperType)
    if t not in (types.FunctionType, types.MethodType)
)


def is_compiled_module(module: Any) -> bool:
    """Report whether a module was loaded from an extension file.

    Parameters
    ----------
    module : Any
        The object to test; anything other than a module gives ``False``.

    Returns
    -------
    bool
        ``True`` when the module's origin is a ``.pyd`` or ``.so`` file.

    Examples
    --------
    >>> import json
    >>> is_compiled_module(json), is_compiled_module("json")
    (False, False)
    """
    if not isinstance(module, types.ModuleType):
        return False
    spec = getattr(module, "__spec__", None)
    origin = getattr(spec, "origin", None) or getattr(module, "__file__", None) or ""
    return is_extension_file(origin)


def is_compiled_callable(obj: Any) -> bool:
    """Report whether an object is a callable implemented in native code.

    Covers the C API, Cython, pybind11 and nanobind.  Python functions,
    bound methods, classes and Cython-compiled functions that keep a
    ``py_func`` do not count.

    Parameters
    ----------
    obj : Any
        The object to test.

    Returns
    -------
    bool
        ``True`` for a native callable.

    Examples
    --------
    >>> is_compiled_callable(len), is_compiled_callable(lambda: 0)
    (True, False)
    """
    if obj is None or isinstance(obj, type) or inspect.isfunction(obj) or inspect.ismethod(obj):
        return False
    if isinstance(obj, (staticmethod, classmethod)):
        return is_compiled_callable(obj.__func__)
    return callable(obj) and not hasattr(obj, "py_func")


def has_text_signature(obj: Any) -> bool:
    """Report whether a compiled callable's signature is only text, so its defaults may be placeholders.

    C API, pybind11 and nanobind callables state their signature in a
    ``__text_signature__`` or docstring line; a Cython ``binding=True``
    function keeps real default values beside a ``__code__`` object.

    Parameters
    ----------
    obj : Any
        The object to test.

    Returns
    -------
    bool
        ``True`` for a compiled callable without a code object.

    Examples
    --------
    >>> has_text_signature(len), has_text_signature(lambda x=0: x)
    (True, False)
    """
    func = getattr(obj, "__func__", obj)
    return is_compiled_callable(func) and not hasattr(func, "__code__")
