"""
``union_style`` applied to annotation source text: ``Optional[X]`` / ``Union[A, B]`` versus ``X | None`` / ``A | B``.
"""
from __future__ import annotations

import ast
import functools

_UNION_NAMES: frozenset[str] = frozenset({"Union", "Optional"})


def _typing_name(node: ast.expr) -> str | None:
    """Return ``Union`` / ``Optional`` for ``Union``, ``typing.Union`` or ``t.Optional``, else ``None``."""
    if isinstance(node, ast.Name) and node.id in _UNION_NAMES:
        return node.id
    if isinstance(node, ast.Attribute) and node.attr in _UNION_NAMES and isinstance(node.value, ast.Name):
        return node.attr
    return None


def _sibling(head: ast.expr, name: str) -> ast.expr:
    """*name* spelled as *head* is (``typing.Union`` gives ``typing.Optional``)."""
    if isinstance(head, ast.Attribute):
        return ast.Attribute(value=head.value, attr=name)
    return ast.Name(name)


def _members(node: ast.expr) -> list[ast.expr]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _members(node.left) + _members(node.right)
    return [node]


def _is_none(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


class _ToModern(ast.NodeTransformer):
    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        kind = _typing_name(node.value)
        if kind is None:
            return node
        args = list(node.slice.elts) if isinstance(node.slice, ast.Tuple) else [node.slice]
        if kind == "Optional":
            args = args + [ast.Constant(None)]
        flat: dict[str, ast.expr] = {}
        for member in (m for arg in args for m in _members(arg)):
            flat.setdefault(ast.dump(member), member)
        args = list(flat.values())
        result = args[0]
        for arg in args[1:]:
            result = ast.BinOp(left=result, op=ast.BitOr(), right=arg)
        return result


class _ToLegacy(ast.NodeTransformer):
    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        if _typing_name(node.value) != "Union" or not isinstance(node.slice, ast.Tuple):
            return node
        rest = [m for m in node.slice.elts if not _is_none(m)]
        if len(rest) == 1 and len(node.slice.elts) == 2:  # Union[X, None] is Optional[X], as X | None is
            return ast.Subscript(value=_sibling(node.value, "Optional"), slice=rest[0])
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        if not isinstance(node.op, ast.BitOr):
            self.generic_visit(node)
            return node
        members = [self.visit(m) for m in _members(node)]
        rest = [m for m in members if not _is_none(m)]
        if len(rest) == 1 and len(members) == 2:
            return ast.Subscript(value=ast.Name("Optional"), slice=rest[0])
        return ast.Subscript(value=ast.Name("Union"), slice=ast.Tuple(elts=members))


class _Unquote(ast.NodeTransformer):
    """Replace quoted forward references by the expression they hold; ``Literal`` / ``Annotated`` arguments stay."""

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        head = node.value.attr if isinstance(node.value, ast.Attribute) else getattr(node.value, "id", "")
        if head == "Literal":
            return node
        if head == "Annotated" and isinstance(node.slice, ast.Tuple) and node.slice.elts:
            node.slice.elts[0] = self.visit(node.slice.elts[0])
            return node
        self.generic_visit(node)
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.expr:
        if not isinstance(node.value, str):
            return node
        try:
            return ast.parse(node.value.strip(), mode="eval").body
        except SyntaxError:
            return node


@functools.lru_cache(maxsize=4096)
def restyle(text: str, modern: bool) -> str:
    """Rewrite the unions in annotation *text* to the modern (``|``) or legacy (``Union``) spelling.

    Quoted forward references are unquoted too (a stub never needs them).
    Text that does not parse is returned unchanged.

    Examples
    --------
    >>> restyle("Optional[Union[int, str]]", modern=True)
    'int | str | None'
    >>> restyle("int | None", modern=False)
    'Optional[int]'
    >>> restyle("Union[str, None]", modern=False)
    'Optional[str]'
    >>> restyle("Union['Element', str]", modern=True)
    'Element | str'
    >>> restyle("Union[int, Optional[str]]", modern=True)
    'int | str | None'
    """
    if not text or not any(c in text for c in ("Union", "Optional", "|", "'", '"')):
        return text
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return text
    before = ast.dump(tree)
    tree = _Unquote().visit(tree)
    new = ast.fix_missing_locations((_ToModern() if modern else _ToLegacy()).visit(tree))
    return text if ast.dump(new) == before else ast.unparse(new)


def style_text(text: str | None, ctx: object) -> str:
    """Apply the run's ``union_style`` to annotation *text*; ``""`` for ``None``. Pure formatting: nothing is
    bound or recorded (:func:`~stubpy.emit.typetext.render_type` does that).

    Examples
    --------
    >>> style_text("Optional[int]", None)
    'int | None'
    """
    if not text:
        return ""
    return restyle(text, getattr(getattr(ctx, "config", None), "union_style", "modern") == "modern")
