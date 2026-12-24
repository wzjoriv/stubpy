"""
Decorators that carry meaning in a stub; all others are dropped.
"""
from __future__ import annotations

import ast

from stubpy._constants import STUB_DECORATORS
from stubpy.emit._constants import PROPERTY_ACCESSOR_DECORATORS

_KEEP_ARGUMENTS: frozenset[str] = frozenset({"deprecated", "dataclass", "dataclass_transform"})


def _parse(text: str) -> ast.expr | None:
    try:
        return ast.parse(text.strip().lstrip("@"), mode="eval").body
    except SyntaxError:
        return None


def decorator_base_name(text: str) -> str:
    """Return the last dotted component of a decorator's callee.

    ``functools.cache(...)`` gives ``cache``. Text that does not parse, or
    that is neither a name nor an attribute, gives ``""``.

    Parameters
    ----------
    text : str
        The decorator source, with or without the leading ``@``.

    Returns
    -------
    str
        The base name, or ``""``.

    See Also
    --------
    stub_decorator : Normalises a decorator for the stub.

    Examples
    --------
    >>> decorator_base_name("functools.lru_cache(maxsize=None)")
    'lru_cache'
    """
    node = _parse(text)
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def _pep702(func: ast.expr, call: ast.Call | None) -> bool:
    """True for :pep:`702`'s ``deprecated``: bare or from ``warnings`` / ``typing_extensions``, called with one
    message and at most ``category`` / ``stacklevel``.

    Examples
    --------
    >>> _pep702(ast.parse("warnings.deprecated", mode="eval").body, ast.parse("d('use g')", mode="eval").body)
    True
    >>> call = ast.parse("d('3.8', alternative='g')", mode="eval").body
    >>> _pep702(ast.parse("_api.deprecated", mode="eval").body, call)
    False
    """
    if isinstance(func, ast.Attribute) and not (
            isinstance(func.value, ast.Name) and func.value.id in ("warnings", "typing_extensions", "typing")):
        return False
    if call is None:
        return False
    message_ok = len(call.args) == 1 and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)
    return message_ok and all(k.arg in ("category", "stacklevel") for k in call.keywords)


def stub_decorator(text: str) -> str | None:
    """Return the stub form of one source decorator, or ``None`` when a stub drops it.

    Module prefixes are removed (``abc.abstractmethod`` gives ``abstractmethod``);
    property accessors keep their owner (``x.setter``); ``deprecated``,
    ``dataclass`` and ``dataclass_transform`` keep their arguments.

    Parameters
    ----------
    text : str
        The decorator source, with or without the leading ``@``.

    Returns
    -------
    str or None
        The decorator without the ``@``, or ``None`` when it carries no meaning in a stub.

    See Also
    --------
    stub_decorators : Applies this to a list.
    decorator_base_name : Returns only the last dotted component.

    Examples
    --------
    >>> stub_decorator("functools.cached_property")
    'cached_property'
    >>> stub_decorator("app.route('/')") is None
    True
    >>> stub_decorator("value.setter")
    'value.setter'
    >>> stub_decorator("overload(len)") is None
    True
    """
    node = _parse(text)
    call = node if isinstance(node, ast.Call) else None
    func = call.func if call is not None else node
    if (
        call is None
        and isinstance(func, ast.Attribute)
        and func.attr in PROPERTY_ACCESSOR_DECORATORS
        and isinstance(func.value, ast.Name)
    ):
        return f"{func.value.id}.{func.attr}"
    if isinstance(func, ast.Attribute):
        base = func.attr
    elif isinstance(func, ast.Name):
        base = func.id
    else:
        return None
    if base not in STUB_DECORATORS:
        return None
    if base == "deprecated" and not _pep702(func, call):
        return None  # a library's own deprecation helper (matplotlib's ``_api.deprecated("3.8", alternative=...)``)
    if call is not None and base in _KEEP_ARGUMENTS:
        return ast.unparse(ast.Call(func=ast.Name(id=base), args=call.args, keywords=call.keywords))
    if call is not None and (call.args or call.keywords):
        return None  # a library's own factory sharing the name (numba's ``@overload(len)`` registers an implementation)
    return base


def stub_decorators(texts: list[str]) -> list[str]:
    """Filter and normalise source decorators with :func:`stub_decorator`, keeping order.

    Parameters
    ----------
    texts : list of str
        The decorator sources.

    Returns
    -------
    list of str
        The decorators a stub keeps, without the ``@``.

    See Also
    --------
    stub_decorator : Handles one decorator.

    Examples
    --------
    >>> stub_decorators(["abc.abstractmethod", "app.route('/')", "staticmethod"])
    ['abstractmethod', 'staticmethod']
    """
    return [d for d in (stub_decorator(t) for t in texts) if d is not None]


def bare_in_source(texts: list[str]) -> frozenset[str]:
    """The stub forms (:func:`stub_decorator`) of the decorators in *texts* the source writes as a bare name: they
    mean what the module binds that name to, so the stub keeps that binding.

    Examples
    --------
    >>> sorted(bare_in_source(["cached_property", "pt.overload", "abc.abstractmethod"]))
    ['cached_property']
    """
    return frozenset(kept for t in texts if (kept := stub_decorator(t)) is not None
                     and "." not in t.lstrip("@").partition("(")[0])

