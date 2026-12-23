"""
Cython pure Python mode types (``cython.int``, ``cython.float[:, ::1]``) in annotation text, as the Python types they convert to.
"""
from __future__ import annotations

import ast
import re

from stubpy.compiled.signatures import BUFFER_TYPE, C_TYPES
from stubpy.state.context import StubContext

_BUFFER_MODULE, _, BUFFER = BUFFER_TYPE.rpartition(".")
INCOMPLETE = "Incomplete"
SUPPLIED: dict[str, str] = {BUFFER: f"from {_BUFFER_MODULE} import {BUFFER}", INCOMPLETE: "from _typeshed import Incomplete"}
_ALIAS = re.compile(r"import cython(\.[\w.]+)?(?: as ([A-Za-z_]\w*))?")
_FROM = re.compile(r"from cython import (\w+)(?: as (\w+))?")
_SPELLED = {"longlong": "long long", "longdouble": "long double"}
_SIGNS = {"u": "unsigned", "s": "signed"}


def cython_aliases(ctx: StubContext) -> frozenset[str]:
    """The names the module binds to the ``cython`` module (``import cython``, ``import cython as cy``).

    Examples
    --------
    >>> ctx = StubContext()
    >>> ctx.import_map = {"cy": "import cython as cy", "cython": "from mylib import cython"}
    >>> sorted(cython_aliases(ctx))
    ['cy']
    """
    found = set()
    for name, statement in (ctx.import_map or {}).items():
        if "cython" not in statement:
            continue
        for line in statement.splitlines():
            m = _ALIAS.fullmatch(line.strip())
            if m and (m[2] == name and not m[1] or not m[2] and name == "cython"):
                found.add(name)
    return frozenset(found)


def cython_module(ctx: StubContext) -> bool:
    """True when the module imports ``cython`` (pure Python mode), so it is written for Cython to compile.

    Examples
    --------
    >>> ctx = StubContext()
    >>> ctx.import_map = {"cy": "import cython as cy"}
    >>> cython_module(ctx), cython_module(StubContext())
    (True, False)
    """
    return bool(ctx.import_map) and bool(cython_aliases(ctx) or cython_names(ctx))


def cython_names(ctx: StubContext) -> dict[str, str]:
    """The names the module imports from ``cython`` (``from cython import double as d``), by local name.

    Examples
    --------
    >>> ctx = StubContext()
    >>> ctx.import_map = {"d": "from cython import double as d", "bint": "from cython import bint"}
    >>> cython_names(ctx)
    {'d': 'double', 'bint': 'bint'}
    """
    found = {}
    for name, statement in (ctx.import_map or {}).items():
        for line in statement.splitlines() if "cython" in statement else ():
            m = _FROM.fullmatch(line.strip())
            if m and (m[2] or m[1]) == name:
                found[name] = m[1]
    return found


def _spelled(name: str) -> str:
    if name.endswith("complex") and name != "complex":
        return f"{_SPELLED.get(name[:-7], name[:-7])} complex"
    return _SPELLED.get(name, name)


def c_type(name: str) -> str | None:
    """The Python type of the pure-mode C type *name* (``uint``, ``longlong``, ``doublecomplex``), else ``None``.

    Examples
    --------
    >>> c_type("ulonglong"), c_type("longdouble"), c_type("doublecomplex"), c_type("bint"), c_type("p_int")
    ('int', 'float', 'complex', 'bool', None)
    """
    names = [_spelled(name)]
    if name[:1] in _SIGNS:
        names.append(f"{_SIGNS[name[0]]} {_spelled(name[1:])}")
    for text in names:
        if text in C_TYPES:
            return C_TYPES[text]
    return None


class _ToPython(ast.NodeTransformer):
    def __init__(self, aliases: frozenset[str], names: dict[str, str]) -> None:
        self.aliases = aliases
        self.names = names
        self.supplied: set[str] = set()

    def _cython(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in self.aliases:
            return node.attr
        if isinstance(node, ast.Name) and node.id in self.names:
            return self.names[node.id]
        return None

    def _name(self, name: str) -> ast.Name:
        if name in SUPPLIED:
            self.supplied.add(name)
        return ast.Name(name)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if self._cython(node.value) is None:
            self.generic_visit(node)
            return node
        dims = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        return self._name(BUFFER if any(isinstance(d, ast.Slice) for d in dims) else INCOMPLETE)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if self._cython(node.func) is None:
            self.generic_visit(node)
            return node
        return self._name(INCOMPLETE)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        name = self._cython(node)
        if name is None:
            self.generic_visit(node)
            return node
        return self._name(c_type(name) or INCOMPLETE)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        name = self._cython(node)
        return node if name is None else self._name(c_type(name) or INCOMPLETE)


def pure_cython_text(text: str, aliases: frozenset[str], names: dict[str, str] | None = None) -> tuple[str, set[str]]:
    """*text* with each Cython type written through an alias in *aliases*, or imported from ``cython`` as a name in
    *names*, replaced by its Python type, and the names of :data:`SUPPLIED` the result uses.

    C numbers become ``int`` / ``float`` / ``complex``, ``bint`` becomes ``bool``, a typed memoryview becomes
    ``Buffer`` and anything else (pointers, structs, C arrays) ``Incomplete``. Text that does not parse or names no
    alias is returned unchanged.

    Examples
    --------
    >>> pure_cython_text("cython.float[:, :, ::1]", frozenset({"cython"}))
    ('Buffer', {'Buffer'})
    >>> pure_cython_text("cy.double | list[cy.bint]", frozenset({"cy"}))
    ('float | list[bool]', set())
    >>> pure_cython_text("d[:, ::1] | i", frozenset(), {"d": "double", "i": "int"})
    ('Buffer | int', {'Buffer'})
    """
    names = names or {}
    if not any(a in text for a in (*aliases, *names)):
        return text, set()
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return text, set()
    before = ast.dump(tree)
    rewrite = _ToPython(aliases, names)
    tree = rewrite.visit(tree)
    return (text, set()) if ast.dump(tree) == before else (ast.unparse(tree), rewrite.supplied)
