"""
The last gate before a stub is written: no name in it is left unbound.

Every emit path should only produce bound names; this pass guarantees it for the finished text. A type
position naming something the stub never binds becomes ``Incomplete``, a default becomes ``...``, a
decorator is dropped and a plain assignment becomes ``name: Incomplete``.

By design nothing reaches it unbound, so a replacement is a stubpy bug: the stub stays valid, and a
:class:`LastGateWarning` says so (the test suite turns it into a failure).
"""
from __future__ import annotations

import ast
import builtins
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from stubpy.emit.typetext import Binder
from stubpy.state.context import StubContext
from stubpy.state.diagnostics import Stage

_BUILTINS = frozenset(dir(builtins)) | {"__file__", "__name__", "__doc__", "__path__", "__package__", "__spec__"}
INCOMPLETE = "Incomplete"


class LastGateWarning(RuntimeWarning):
    """The last gate replaced a name an emit path left unbound: a stubpy bug, worth reporting."""


@dataclass(frozen=True)
class _Edit:
    start: tuple[int, int]
    end: tuple[int, int]
    text: str


def _bound(tree: ast.Module) -> set[str] | None:
    """Every name the stub binds in any scope; ``None`` when a star import makes that unknowable."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    return None
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
            names.update(p.name for p in getattr(node, "type_params", []))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif type(node).__name__ == "TypeAlias":
            names.add(node.name.id)  # type: ignore[attr-defined]
            names.update(p.name for p in getattr(node, "type_params", []))
    return names


_OPEN_BASES = frozenset({"Generic", "Protocol", "object"})


def _class_members(tree: ast.Module) -> dict[str, set[str]]:
    """``{dotted class: names its body defines}`` for the stub's classes whose bases add no members (none, or only
    ``Generic`` / ``Protocol``): the only ones where a missing ``Class.member`` is certainly undefined."""
    found: dict[str, set[str]] = {}

    def walk(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.If):
                walk(node.body + node.orelse, prefix)
            elif isinstance(node, ast.ClassDef):
                path = f"{prefix}{node.name}"
                heads = {ast.unparse(b.value if isinstance(b, ast.Subscript) else b).rpartition(".")[2]
                         for b in node.bases}
                if heads <= _OPEN_BASES and not node.keywords:
                    found[path] = _defined(node.body)
                walk(node.body, f"{path}.")

    walk(tree.body, "")
    return found


def _defined(body: list[ast.stmt]) -> set[str]:
    names: set[str] = set()
    for node in body:
        if isinstance(node, ast.If):
            names |= _defined(node.body + node.orelse)
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return names


def _missing_member(node: ast.expr, root: str, members_of: dict[str, set[str]]) -> bool:
    """True when the chain *node* (``Outer.Inner.X``) names a member a fully known stub class lacks."""
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    path = root
    for part in reversed(parts):
        members = members_of.get(path)
        if members is None:
            return False
        if part not in members:
            return True
        path = f"{path}.{part}"
    return False


def _unbound_in(expr: ast.expr | None, bound: set[str], members_of: dict[str, set[str]] | None = None,
                ) -> list[ast.expr]:
    """The maximal ``Name`` / ``a.b`` chains in *expr* whose root name is unbound, or that name a member a stub class
    without open bases does not define."""
    if expr is None:
        return []
    found: list[ast.expr] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, (ast.Attribute, ast.Name)):
            cur: ast.AST = node
            while isinstance(cur, ast.Attribute):
                cur = cur.value
            if isinstance(cur, ast.Name):
                if cur.id not in bound and cur.id not in _BUILTINS or (
                        isinstance(node, ast.Attribute) and _missing_member(node, cur.id, members_of or {})):
                    found.append(node)  # type: ignore[arg-type]
                return
        if isinstance(node, ast.Constant):
            return
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(expr)
    return found


def _span(node: ast.AST) -> tuple[tuple[int, int], tuple[int, int]]:
    return (node.lineno, node.col_offset), (node.end_lineno or node.lineno, node.end_col_offset or 0)  # type: ignore[attr-defined]


def _edits(tree: ast.Module, bound: set[str]) -> tuple[list[_Edit], set[str]]:
    members_of = _class_members(tree)
    edits: list[_Edit] = []
    names: set[str] = set()

    def note(nodes: list[ast.expr]) -> list[ast.expr]:
        for n in nodes:
            cur = n
            while isinstance(cur, ast.Attribute):
                cur = cur.value
            names.add(cur.id)  # type: ignore[attr-defined]
        return nodes

    def types(expr: ast.expr | None) -> None:
        edits.extend(_Edit(*_span(n), INCOMPLETE) for n in note(_unbound_in(expr, bound, members_of)))

    def whole(expr: ast.expr | None, text: str) -> None:
        if expr is not None and note(_unbound_in(expr, bound, members_of)):
            edits.append(_Edit(*_span(expr), text))

    for node in ast.walk(tree):
        for param in getattr(node, "type_params", None) or ():
            types(getattr(param, "bound", None))
            types(getattr(param, "default_value", None))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg]:
                if arg is not None:
                    types(arg.annotation)
            for default in [*a.defaults, *a.kw_defaults]:
                whole(default, "...")
            types(node.returns)
            for deco in node.decorator_list:
                _decorator(deco, bound, note, edits)
        elif isinstance(node, ast.ClassDef):
            for base in node.bases:
                types(base)
            for kw in node.keywords:
                types(kw.value)
            for deco in node.decorator_list:
                _decorator(deco, bound, note, edits)
        elif isinstance(node, ast.AnnAssign):
            types(node.annotation)
            if node.value is not None:
                alias = isinstance(node.annotation, (ast.Name, ast.Attribute)) and (
                    ast.unparse(node.annotation).rpartition(".")[2] == "TypeAlias")
                if alias:
                    types(node.value)
                else:
                    whole(node.value, "...")
        elif type(node).__name__ == "TypeAlias":
            types(node.value)  # type: ignore[attr-defined]
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if note(_unbound_in(node.value, bound, members_of)):
                edits.append(_Edit(*_span(node), f"{node.targets[0].id}: {INCOMPLETE}"))
    return edits, names


def _decorator(deco: ast.expr, bound: set[str], note, edits: list[_Edit]) -> None:  # type: ignore[no-untyped-def]
    if note(_unbound_in(deco, bound)):
        (line, _), (end, _) = _span(deco)
        edits.append(_Edit((line, -1), (end, -1), ""))


def _byte_offsets() -> bool:
    """True when AST column offsets count UTF-8 bytes (CPython, PyPy); GraalPy counts characters."""
    return ast.parse("é = 1").body[0].end_col_offset == len("é = 1".encode())  # type: ignore[attr-defined]


_BYTES = _byte_offsets()


def _apply(text: str, edits: list[_Edit]) -> str:
    lines: list[Any] = [line.encode("utf-8") if _BYTES else line for line in text.split("\n")]
    removed: set[int] = set()
    taken: list[tuple[tuple[int, int], tuple[int, int]]] = []
    for e in sorted(edits, key=lambda e: (e.start, (-e.end[0], -e.end[1]))):
        if any(s <= e.start and e.end <= t for s, t in taken):
            continue  # inside an edit already made (a default holding several unbound names)
        taken.append((e.start, e.end))
    keep = [e for e in edits if (e.start, e.end) in taken]
    for e in sorted(keep, key=lambda e: e.start, reverse=True):
        if e.start[1] == -1:
            removed.update(range(e.start[0] - 1, e.end[0]))
            continue
        (sl, sc), (el, ec) = e.start, e.end
        first, last = lines[sl - 1], lines[el - 1]
        lines[sl - 1: el] = [first[:sc] + (e.text.encode("utf-8") if _BYTES else e.text) + last[ec:]]
    return "\n".join(line.decode("utf-8") if _BYTES else line for i, line in enumerate(lines) if i not in removed)


def bind_or_replace(text: str, header: str = "") -> tuple[str, list[str]]:
    """Return the stub body *text* with every unbound name replaced, and the names that were replaced (sorted).

    Names *header* (the stub's import lines) binds count as bound. The caller imports ``Incomplete`` when
    the result uses it and nothing binds it.

    Examples
    --------
    >>> bind_or_replace("from typing import Any\\ndef f(x: Any, y: Gone = Missing) -> Gone: ...\\n")
    ('from typing import Any\\ndef f(x: Any, y: Incomplete = ...) -> Incomplete: ...\\n', ['Gone', 'Missing'])
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text, []
    try:
        head = _bound(ast.parse(header)) if header else set()
    except SyntaxError:
        head = set()
    bound = _bound(tree)
    if bound is None or head is None:
        return text, []
    bound |= head
    edits, names = _edits(tree, bound | {INCOMPLETE})
    if not edits:
        return text, []
    return _apply(text, edits), sorted(names)


def bound_stub(body: str, header_for: Callable[[str], str], ctx: StubContext, where: str) -> tuple[str, str]:
    """Return ``(header, body)`` for a stub whose body names nothing unbound; replaced names become a warning."""
    header = header_for(body)
    if (unimported := _imported_over(body, header)) != body:
        body, header = unimported, header_for(unimported)
    body, names = bind_or_replace(body, header)
    if not names:
        return header, body
    message = f"names the stub cannot bind were replaced: {', '.join(names)}"
    ctx.diagnostics.warning(Stage.GENERATOR, where, message)
    warnings.warn(f"{where}: {message} (a stubpy bug; the stub stays valid)", LastGateWarning, stacklevel=2)
    Binder(ctx).record_import(INCOMPLETE, f"from _typeshed import {INCOMPLETE}", overwrite=False)
    return header_for(body), body


def _imported_over(body: str, header: str) -> str:
    """*body* without its top-level ``name: Incomplete`` lines for names an import of *header* binds.

    A module-level name the stub cannot type is declared ``Incomplete``; when the stub also imports that name
    (``codec = importlib.import_module("json")`` used as ``codec.JSONEncoder``), the import says more and a second
    binding would be a redefinition.
    """
    if not header or f": {INCOMPLETE}" not in body:
        return body
    try:
        imported = {(a.asname or a.name).split(".")[0] for node in ast.parse(header).body
                    if isinstance(node, (ast.Import, ast.ImportFrom)) for a in node.names}
    except SyntaxError:
        return body
    lines = body.split("\n")
    kept = [line for line in lines if line.partition(":")[0] not in imported or line != f"{line.partition(':')[0]}: {INCOMPLETE}"]
    return body if len(kept) == len(lines) else "\n".join(kept)
