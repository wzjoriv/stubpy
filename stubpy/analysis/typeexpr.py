"""
Annotation text read as a type expression: whether a stub may hold it, and whether it admits ``None``.
"""
from __future__ import annotations

import ast
from functools import lru_cache

__all__ = ["admits_none", "is_type_expression"]

_ALLOWED = (ast.Name, ast.Attribute, ast.Subscript, ast.Tuple, ast.List, ast.Constant, ast.Load, ast.UnaryOp,
            ast.USub, ast.Starred)  # ``Literal[-1]``, ``Callable[[int], str]``, ``tuple[*Ts]``


@lru_cache(maxsize=4096)
def is_type_expression(text: str) -> bool:
    """True unless *text* uses a form no type expression has: a call (``Validated(int)``), a lambda, a comparison,
    arithmetic other than ``|``, a tuple or list outside a subscript (``-> (int, None)``). ``Annotated``'s metadata (everything after its first argument) may be anything.

    Examples
    --------
    >>> is_type_expression("dict[str, int] | None"), is_type_expression("Validated(int)")
    (True, False)
    >>> is_type_expression("Annotated[int, Field(gt=0)]")
    True
    >>> is_type_expression("(int, None)"), is_type_expression("Callable[[int], tuple[str, ...]]")
    (False, True)
    """
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError:
        return True  # not ours to judge: other rules see text that does not parse
    return _valid(node)


def _valid(node: ast.AST, in_slice: bool = False) -> bool:
    """*in_slice*: *node* is a subscript's argument, the one place a tuple or a list (``Callable[[int], str]``) may be."""
    if isinstance(node, ast.Subscript) and _name(node.value) == "Annotated":
        first = node.slice.elts[0] if isinstance(node.slice, ast.Tuple) and node.slice.elts else node.slice
        return _valid(first, in_slice=True)
    if isinstance(node, ast.BinOp):
        return isinstance(node.op, ast.BitOr) and _valid(node.left) and _valid(node.right)
    if not isinstance(node, _ALLOWED) or isinstance(node, (ast.Tuple, ast.List)) and not in_slice:
        return False
    if isinstance(node, ast.Subscript):
        return _valid(node.value) and _valid(node.slice, in_slice=True)
    if isinstance(node, ast.Tuple):
        return all(_valid(e, in_slice=True) for e in node.elts)
    return all(_valid(child) for child in ast.iter_child_nodes(node))


def _name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None


_ADMITS = frozenset({"None", "NoneType", "Any", "object", "Incomplete", "Optional"})


@lru_cache(maxsize=4096)
def admits_none(text: str) -> bool:
    """True when the type *text* already takes ``None``: a union with ``None``, ``Optional[...]``, ``Any``,
    ``object``, ``Incomplete``; also text that does not parse, which is left as it is.

    Examples
    --------
    >>> admits_none("int | None"), admits_none("Optional[str]"), admits_none("ParserRuleContext")
    (True, True, False)
    >>> admits_none("Union[int, None]"), admits_none("Annotated[Any, 'x']"), admits_none("list[None]")
    (True, True, False)
    """
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError:
        return True
    return _takes_none(node)


def _takes_none(node: ast.AST) -> bool:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _takes_none(node.left) or _takes_none(node.right)
    if isinstance(node, ast.Constant):
        if node.value is None:
            return True
        return admits_none(node.value) if isinstance(node.value, str) else False
    if isinstance(node, ast.Subscript):
        base = _name(node.value)
        args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        if base == "Optional":
            return True
        if base == "Union":
            return any(_takes_none(a) for a in args)
        return base == "Annotated" and bool(args) and _takes_none(args[0])
    return _name(node) in _ADMITS


def constructed_generic(value: str | None, name: str) -> str | None:
    """The subscripted class *value* calls (``Box[int]`` for ``Box[int]()``) when it is class *name*, else
    ``None``: the instance's run-time type has lost the arguments.

    Examples
    --------
    >>> constructed_generic("Box[int]()", "Box"), constructed_generic("m.Box[str, T](1)", "m.Box")
    ('Box[int]', 'm.Box[str, T]')
    >>> constructed_generic("Box()", "Box") is None, constructed_generic("Other[int]()", "Box") is None
    (True, True)
    """
    try:
        node = ast.parse((value or "").strip(), mode="eval").body
    except SyntaxError:
        return None
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Subscript)):
        return None
    func = node.func
    return ast.unparse(func) if ast.unparse(func.value) == name and is_type_expression(ast.unparse(func)) else None
