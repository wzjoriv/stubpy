"""
Whether annotation text is a type expression a stub may hold.
"""
from __future__ import annotations

import ast
from functools import lru_cache

_ALLOWED = (ast.Name, ast.Attribute, ast.Subscript, ast.Tuple, ast.List, ast.Constant, ast.Load, ast.UnaryOp,
            ast.USub, ast.Starred)  # ``Literal[-1]``, ``Callable[[int], str]``, ``tuple[*Ts]``


@lru_cache(maxsize=4096)
def is_type_expression(text: str) -> bool:
    """True unless *text* uses a form no type expression has: a call (``Validated(int)``), a lambda, a comparison,
    arithmetic other than ``|``. ``Annotated``'s metadata (everything after its first argument) may be anything.

    Examples
    --------
    >>> is_type_expression("dict[str, int] | None"), is_type_expression("Validated(int)")
    (True, False)
    >>> is_type_expression("Annotated[int, Field(gt=0)]")
    True
    """
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError:
        return True  # not ours to judge: other rules see text that does not parse
    return _valid(node)


def _valid(node: ast.AST) -> bool:
    if isinstance(node, ast.Subscript) and _name(node.value) == "Annotated":
        first = node.slice.elts[0] if isinstance(node.slice, ast.Tuple) and node.slice.elts else node.slice
        return _valid(first)
    if isinstance(node, ast.BinOp):
        return isinstance(node.op, ast.BitOr) and _valid(node.left) and _valid(node.right)
    if not isinstance(node, _ALLOWED):
        return False
    return all(_valid(child) for child in ast.iter_child_nodes(node))


def _name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None
