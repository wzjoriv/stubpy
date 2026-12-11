"""
Methods a ParamSpec descriptor replaced, written back as methods with the source signature.
"""
from __future__ import annotations

import collections.abc
import dataclasses
import inspect
import typing
from typing import Any

from stubpy.analysis.harvest.models import FunctionInfo, RawParam
from stubpy.emit.typetext import Binder
from stubpy.state.context import StubContext

from ..annotations import annotation_to_str
from ..ast_only import emit_method_from_ast

_POSITIONAL = ("POSITIONAL_ONLY", "POSITIONAL_OR_KEYWORD")


def _hints(fn: object) -> dict[str, Any] | None:
    try:
        return typing.get_type_hints(fn)
    except Exception:
        return None


def _instance_get(kind: type) -> tuple[inspect.Parameter, dict[str, Any]] | None:
    """The object parameter and hints of *kind*'s ``__get__`` variant for instance access."""
    get = inspect.getattr_static(kind, "__get__", None)
    if not inspect.isfunction(get):
        return None
    get_overloads = getattr(typing, "get_overloads", None)
    for variant in (get_overloads(get) if get_overloads is not None else []) or [get]:
        hints = _hints(variant)
        params = list(inspect.signature(variant).parameters.values())
        if hints is None or len(params) < 2:
            continue
        if hints.get(params[1].name, Any) not in (None, type(None)):
            return params[1], hints
    return None


def _consumes_receiver(kind: type, spec: Any) -> bool | None:
    """True for ``__init__(fn: Callable[Concatenate[Any, P], ...])``, False for ``Callable[P, ...]``, else None."""
    init = inspect.getattr_static(kind, "__init__", None)
    hints = _hints(init) if inspect.isfunction(init) else None
    params = list(inspect.signature(init).parameters.values())[1:] if hints is not None else []
    if not params or typing.get_origin(hints.get(params[0].name)) is not collections.abc.Callable:
        return None
    first = typing.get_args(hints[params[0].name])[0]
    if first is spec:
        return False
    args = typing.get_args(first)
    if typing.get_origin(first) is typing.Concatenate and len(args) == 2 and args[1] is spec:
        return True
    return None


def _bound_argument(cls: type, base: Any, index: int) -> Any:
    """What *cls* passes to generic *base* at *index* through its ``__orig_bases__`` chain, or None."""
    for orig in cls.__dict__.get("__orig_bases__", ()):
        origin = typing.get_origin(orig) or orig
        args = typing.get_args(orig)
        if origin is base:
            return args[index] if index < len(args) else None
        if not isinstance(origin, type) or not args:
            continue
        found = _bound_argument(origin, base, index)
        if isinstance(found, typing.TypeVar):
            params = origin.__dict__.get("__parameters__", ())
            found = args[params.index(found)] if found in params and len(params) == len(args) else None
        if found is not None:
            return found
    return None


def _return_text(cls: type, result: Any, accessor: Any, ctx: StubContext) -> str:
    if not isinstance(result, typing.TypeVar):
        return annotation_to_str(result, ctx)
    args = typing.get_args(accessor)
    bound = _bound_argument(cls, typing.get_origin(accessor), args.index(result)) if result in args else None
    if isinstance(bound, typing.ForwardRef):
        return bound.__forward_arg__
    if isinstance(bound, str):
        return bound
    return annotation_to_str(bound, ctx) if bound is not None else ""


def preset_method_lines(cls: type, value: object, minfo: FunctionInfo, ctx: StubContext) -> list[str] | None:
    """The method stub for a ``def`` replaced by a descriptor whose ``__get__`` returns ``Callable[P, Y]``.

    ``P`` is the descriptor's ParamSpec bound from the decorated function, so the member keeps that function's
    parameters and returns ``Y``; a ``Y`` taken from the accessor's type arguments is resolved through *cls*'s
    generic bases. None when the descriptor does not match that shape.

    Examples
    --------
    >>> from typing import Any, Callable, Concatenate, Generic, ParamSpec
    >>> P = ParamSpec("P")
    >>> class Preset(Generic[P]):
    ...     def __init__(self, fn: Callable[Concatenate[Any, P], object]) -> None: ...
    ...     def __get__(self, obj: object, owner: type | None = None) -> Callable[P, int]: ...
    >>> class A:
    ...     pass
    >>> from stubpy.analysis.harvest import ast_harvest
    >>> info = ast_harvest("def go(self, n: int = 1): ...").functions[0]
    >>> preset_method_lines(A, Preset(lambda s: 0), info, StubContext())
    ['    def go(self, n: int = 1) -> int: ...']
    """
    kind = type(value)
    found = _instance_get(kind)
    if found is None:
        return None
    accessor_param, hints = found
    result = hints.get("return")
    args = typing.get_args(result)
    if typing.get_origin(result) is not collections.abc.Callable or len(args) != 2:
        return None
    spec = args[0]
    if not isinstance(spec, typing.ParamSpec) or spec not in kind.__dict__.get("__parameters__", ()):
        return None
    consumed = _consumes_receiver(kind, spec)
    raw = list(minfo.raw_params)
    if consumed is None or (consumed and (not raw or raw[0].kind not in _POSITIONAL)):
        return None
    annotations = dict(minfo.raw_arg_annotations or {})
    if consumed:
        annotations.pop(raw[0].name, None)
        raw = raw[1:]
    receiver_kind = "POSITIONAL_ONLY" if any(p.kind == "POSITIONAL_ONLY" for p in raw) else "POSITIONAL_OR_KEYWORD"
    ret = _return_text(cls, args[1], hints.get(accessor_param.name), ctx)
    if not ret:
        Binder(ctx).record_import("Any", "from typing import Any", overwrite=False)
        ret = "Any"
    method = dataclasses.replace(minfo, decorators=[], raw_params=[RawParam("self", receiver_kind), *raw],
                                 raw_arg_annotations=annotations, hint_returns=ret, hint_signature=None)
    return emit_method_from_ast(method, ctx)
