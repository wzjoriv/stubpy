"""
Module-level directives: ``# stubpy: ignore`` and ``__all__``.
"""
from __future__ import annotations

import ast
import re

_IGNORE_RE = re.compile(r"#\s*stubpy\s*:\s*ignore\b", re.IGNORECASE)


def has_ignore_directive(source: str) -> bool:
    """Return ``True`` if a ``# stubpy: ignore`` comment is in the module header.

    The header is the leading comments and blank lines, the module docstring, and the comments right after it:
    everything before the first statement. A directive further down does not count.

    Examples
    --------
    >>> has_ignore_directive("# STUBPY: IGNORE\\nclass Foo: pass\\n")
    True
    >>> has_ignore_directive("'Doc.'\\n# stubpy: ignore\\nclass Foo: pass\\n")
    True
    >>> has_ignore_directive("class Foo: pass\\n# stubpy: ignore")
    False
    """
    lines = source.splitlines()
    docstring_end = _docstring_end(source)
    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or number <= docstring_end:
            continue
        if stripped.startswith("#"):
            if _IGNORE_RE.search(stripped):
                return True
            continue
        break
    return False


def _docstring_end(source: str) -> int:
    """The last line of the module docstring, or 0 without one (or when the source does not parse)."""
    try:
        body = ast.parse(source).body
    except (SyntaxError, ValueError):
        return 0
    first = body[0] if body else None
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
        return first.end_lineno or first.lineno
    return 0


def _all_items(node: ast.expr) -> tuple[list[str], list[str]] | None:
    """Return ``(strings, spliced_names)`` of a list/tuple display or a ``+`` of displays, else ``None``.

    ``*name`` entries and ``mod.__all__`` operands are spliced names; any other non-string entry makes the
    result ``None``.
    """
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _all_items(node.left), _all_items(node.right)
        if left is None or right is None:
            return None
        return left[0] + right[0], left[1] + right[1]
    if isinstance(node, ast.Attribute) and node.attr == "__all__" and isinstance(node.value, ast.Name):
        return [], [f"{node.value.id}.__all__"]
    if not isinstance(node, (ast.List, ast.Tuple)):
        return None
    strings: list[str] = []
    spliced: list[str] = []
    for e in node.elts:
        if isinstance(e, ast.Constant) and isinstance(e.value, str):
            strings.append(e.value)
        elif isinstance(e, ast.Starred) and isinstance(e.value, ast.Name):
            spliced.append(e.value.id)
        else:
            return None
    return strings, spliced


def extract_all_call(node: ast.Expr) -> tuple[list[str], list[str]] | None | bool:
    """``(strings, spliced)`` added by ``__all__.extend(...)`` / ``.append("x")``; ``False`` for another change.

    ``None`` means the statement does not touch ``__all__``.
    """
    call = node.value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and isinstance(call.func.value, ast.Name) and call.func.value.id == "__all__"):
        return None
    if call.func.attr == "extend" and len(call.args) == 1:
        return _all_items(call.args[0]) or False
    if call.func.attr == "append" and len(call.args) == 1:
        arg = call.args[0]
        return ([arg.value], []) if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else False
    return False


def extract_all(node: ast.Assign | ast.AnnAssign) -> tuple[list[str], list[str]] | None:
    """Return ``(strings, spliced_names)`` of ``__all__ = [..., *other_all]`` or ``__all__: Final = (...)``, or
    ``None``."""
    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if node.value is not None else []
    for target in targets:
        if isinstance(target, ast.Name) and target.id == "__all__":
            return _all_items(node.value)
    return None


def extract_all_extension(node: ast.AugAssign) -> tuple[list[str], list[str]] | None:
    """Return the ``(strings, spliced_names)`` added by ``__all__ += [...]``, or ``None``."""
    if isinstance(node.target, ast.Name) and node.target.id == "__all__" and isinstance(node.op, ast.Add):
        return _all_items(node.value)
    return None
