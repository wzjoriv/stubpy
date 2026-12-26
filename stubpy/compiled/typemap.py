"""
Turn the fully qualified type names bindings print into stub annotations plus the imports they need.
"""
from __future__ import annotations

import ast
import builtins
import importlib.util
import re
import sys
import types
from typing import Any

from stubpy._constants import TYPING_CANDIDATES
from stubpy.analysis.exports import public_home
from stubpy.analysis.held_submodules import held_home, is_held_submodule
from stubpy.analysis.imports import add_module_import
from stubpy.analysis.origins import relative_module

__all__ = ["TypeMapper", "caller_annotation", "portable_annotation"]

_BARE_MODULES = frozenset({"typing", "typing_extensions", "collections.abc", "builtins"})


def _dotted(node: ast.expr) -> list[str] | None:
    """``["a", "b", "C"]`` for an ``a.b.C`` chain, else ``None``."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.insert(0, node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    return [node.id, *parts]


def _is_module(name: str) -> bool:
    """True when *name* is a module, checked without importing new top-level packages."""
    if name in sys.modules:
        return True
    if name.partition(".")[0] not in sys.modules:
        return False
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def module_of(parts: list[str]) -> int:
    """Count the leading segments of a dotted name that form its module.

    Parameters
    ----------
    parts : list of str
        The segments of a dotted name, e.g. ``["collections", "abc", "Sized"]``.

    Returns
    -------
    int
        The number of leading segments naming a module; at least ``1``.

    Examples
    --------
    >>> module_of(["collections", "abc", "Sized"])
    2
    >>> module_of(["typing", "Any"])
    1
    """
    for i in range(len(parts) - 1, 0, -1):
        if _is_module(".".join(parts[:i])):
            return i
    for i, part in enumerate(parts[:-1]):
        if part[:1].isupper():
            return max(i, 1)
    return max(len(parts) - 1, 1)


def _module_import(name: str, stmt: str) -> str:
    """*stmt*, or ``import real as name`` when it imports *name* from a module that holds it as a module.

    A stub does not re-export a plain import, so ``from pkg._typing import npt`` (``npt`` being
    ``numpy.typing`` there) is written as ``import numpy.typing as npt``.
    """
    head, _, tail = stmt.partition(" import ")
    if not head.startswith("from ") or head.startswith("from ."):
        return stmt
    value = getattr(sys.modules.get(head[5:].strip()), tail.split(" as ")[0].strip(), None)
    if not isinstance(value, types.ModuleType):
        return stmt
    return f"import {value.__name__}" if value.__name__ == name else f"import {value.__name__} as {name}"


def _name_chain(parts: list[str]) -> ast.expr:
    node: ast.expr = ast.Name(id=parts[0], ctx=ast.Load())
    for part in parts[1:]:
        node = ast.Attribute(value=node, attr=part, ctx=ast.Load())
    return node


_VALUE_FORMS = frozenset({"Literal", "Annotated"})


def _imported_as(name: str, statement: str | None) -> str:
    """The name *statement* imports under *name* (``Literal`` for ``from typing import Literal as L``), else *name*.

    Examples
    --------
    >>> _imported_as("L", "from typing import Literal as L"), _imported_as("L", None)
    ('Literal', 'L')
    """
    found = re.fullmatch(rf"from [\w.]+ import (\w+) as {re.escape(name)}", statement or "")
    return found.group(1) if found else name


class TypeMapper(ast.NodeTransformer):
    """Rewrite annotation text for the stub of module *module_name*.

    Names from the module itself become bare (``pkg._ext.Mode`` gives
    ``Mode``), ``typing`` / ``typing_extensions`` / ``collections.abc``
    names become bare with a ``from`` import, other qualified names stay
    qualified with an ``import`` of their module, and unknown bare names
    become ``Any``.  :attr:`imports` maps each bound name to its import, keyed
    as a source's own imports are (``import a.b`` under ``a``).

    Parameters
    ----------
    module_name : str
        The dotted name of the module the stub is for.
    local_names : set of str, optional
        Names defined in that module, kept as written.  Defaults to empty.
    known_imports : dict, optional
        Imports of the hand-written stub beside the module, by bound name.
    namespace : dict, optional
        The module's runtime namespace; a class it only imported is imported in the stub too.
    own_classes : set of str, optional
        Classes the stub defines even when their ``__module__`` names another module (a C type
        named after its parent package); never imported.

    Examples
    --------
    >>> m = TypeMapper("pkg._ext", {"Mode"})
    >>> m("pkg._ext.Mode | typing.SupportsInt")
    'Mode | SupportsInt'
    >>> m.imports
    {'SupportsInt': 'from typing import SupportsInt'}
    """

    def __init__(self, module_name: str, local_names: set[str] | frozenset[str] = frozenset(),
                 known_imports: dict[str, str] | None = None, namespace: dict[str, Any] | None = None,
                 own_classes: set[str] | frozenset[str] = frozenset()) -> None:
        self.module_name = module_name
        self.local_names = set(local_names)
        self.namespace = namespace or {}
        self.own_classes = set(own_classes)
        self.known_imports = dict(known_imports or {})
        self.imports: dict[str, str] = {}
        self._in_value = 0

    def __call__(self, text: str | None) -> str | None:
        if not text:
            return None
        try:
            tree = ast.parse(text, mode="eval")
        except SyntaxError:
            return None
        return ast.unparse(self.visit(tree))

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        """Rewrite a dotted name: bare for the module itself and typing names, else qualified with an import."""
        parts = _dotted(node)
        if parts is None:
            return self.generic_visit(node)
        known = self.known_imports.get(parts[0])
        if known is not None:
            self.imports.setdefault(parts[0], _module_import(parts[0], known))
            if known == f"from {'.'.join(parts[:-1])} import {parts[-1]}" and parts[0] == parts[-1]:
                return ast.Name(id=parts[0], ctx=ast.Load())  # datetime.datetime under from datetime import datetime
            return node
        own = self.module_name.split(".")
        if parts[:len(own)] == own and len(parts) > len(own):
            return _name_chain(parts[len(own):])
        if parts[0] in self.local_names and not isinstance(self.namespace.get(parts[0]), types.ModuleType):
            return node  # ``_ParamsT.args``, ``Mode.FAST``: a name of this stub, not a module to import
        if is_held_submodule(self.namespace, parts[0]):
            return node  # a submodule this extension builds: the stub package re-exports it under that name
        if parts[0] not in sys.modules and (home := held_home(parts[0])) is not None:
            add_module_import(self.imports, home)
            return _name_chain([*home.split("."), *parts[1:]])
        split = module_of(parts)
        module, rest = ".".join(parts[:split]), parts[split:]
        if module in _BARE_MODULES and len(rest) == 1 and rest[0] not in self.local_names:
            if module != "builtins":
                self.imports.setdefault(rest[0], f"from {module} import {rest[0]}")
            return ast.Name(id=rest[0], ctx=ast.Load())
        add_module_import(self.imports, module)
        return node

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        """``Literal[...]`` values and ``Annotated[T, ...]`` metadata keep their strings; types are mapped."""
        head = node.value
        name = head.attr if isinstance(head, ast.Attribute) else head.id if isinstance(head, ast.Name) else ""
        if isinstance(head, ast.Name) and (real := _imported_as(name, self.known_imports.get(name))) in _VALUE_FORMS \
                and real != name:  # ``L["add"]`` under ``Literal as L``: spelled as the form, which later steps read
            self.imports.setdefault(real, f"from typing import {real}")
            head, name = ast.Name(id=real, ctx=ast.Load()), real
        node.value = self.visit(head)
        if name == "Literal":
            return node
        if name == "Annotated" and isinstance(node.slice, ast.Tuple) and node.slice.elts:
            first, *metadata = node.slice.elts
            node.slice.elts = [self.visit(first), *(self._values(m) for m in metadata)]
            return node
        node.slice = self.visit(node.slice)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        """A call (``dict(order='C')`` in ``Annotated`` metadata) is a value: its strings stay strings."""
        self._in_value += 1
        try:
            return self.generic_visit(node)
        finally:
            self._in_value -= 1

    def _values(self, node: ast.expr) -> ast.expr:
        """Map the names in a value expression, leaving its string constants alone."""
        self._in_value += 1
        try:
            return self.visit(node)
        finally:
            self._in_value -= 1

    def visit_Constant(self, node: ast.Constant) -> ast.expr:
        """A quoted annotation (Cython keeps ``'ArrayLike'`` as text): map what it names, without the quotes."""
        if not isinstance(node.value, str) or self._in_value:
            return node
        try:
            inner = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return node
        return self.visit(inner)

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        """A ``|`` union with an ``Any`` member is ``Any`` (an unknown ``Pool`` in ``Pool | None``)."""
        self.generic_visit(node)
        if isinstance(node.op, ast.BitOr) and any(isinstance(side, ast.Name) and side.id == "Any"
                                                  for side in (node.left, node.right)):
            return ast.Name(id="Any", ctx=ast.Load())
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        """Keep a known bare name (importing it when the module only imported it); replace an unknown one with
        ``Any``."""
        name = node.id
        if name in self.local_names:
            self._import_foreign(name)
            return node
        if hasattr(builtins, name) or name in TYPING_CANDIDATES:
            return node
        known = self.known_imports.get(name)
        if known is not None and not known.endswith("*"):  # the hand-written stub beside the module imports it
            self.imports.setdefault(name, known)
            return node
        return ast.Name(id="Any", ctx=ast.Load())

    def _import_foreign(self, name: str) -> None:
        """Import a class the module only imported (scipy's ``LinearOperator`` in a ``.pyx``) from its public home,
        relative inside the package as the Binder writes it."""
        obj = self.namespace.get(name)
        home = getattr(obj, "__module__", None)
        if (not isinstance(obj, type) or not isinstance(home, str) or home in (self.module_name, "builtins")
                or name in self.own_classes):  # a class this stub defines (named after its parent package)
            return
        module = relative_module(public_home(home, name, obj, self.module_name), self.module_name, "__path__" in self.namespace)
        self.imports.setdefault(name, f"from {module} import {name}")


def portable_annotation(text: str | None) -> str | None:
    """Drop ``typing.`` / ``collections.abc.`` prefixes from an annotation.

    Used where no import can be added (a Python stub that inherits a
    compiled signature).

    Parameters
    ----------
    text : str or None
        The annotation text.

    Returns
    -------
    str or None
        The annotation with bare names, or ``None`` when *text* is empty,
        unparsable or names other modules.

    See Also
    --------
    caller_annotation : Rewrite with the imports it needs instead of refusing.

    Examples
    --------
    >>> portable_annotation("typing.SupportsFloat | int"), portable_annotation("numpy.ndarray")
    ('SupportsFloat | int', None)
    """
    mapper = TypeMapper("")
    mapped = mapper(text)
    if mapped is None or any(not stmt.startswith("from typing import") for stmt in mapper.imports.values()):
        return None
    return mapped


def caller_annotation(text: str | None, owner_module: str, namespace: dict) -> tuple[str | None, dict[str, str]]:
    """Rewrite an annotation for a Python module that calls into a compiled module.

    ``owner.Name`` becomes ``Name`` when *namespace* binds that same object;
    other qualified names stay qualified with an ``import``.

    Parameters
    ----------
    text : str or None
        The annotation text.
    owner_module : str
        The dotted name of the compiled module the annotation comes from.
    namespace : dict
        The calling module's namespace, mapping bound names to objects.

    Returns
    -------
    tuple of (str or None, dict of str to str)
        The rewritten annotation and the imports it needs (bound name to
        statement); ``(None, {})`` when *text* is empty, unparsable or
        names a module that cannot be found.

    See Also
    --------
    portable_annotation : The variant for places where no import can be added.

    Examples
    --------
    >>> caller_annotation("typing.SupportsFloat", "pkg._ext", {})
    ('SupportsFloat', {'SupportsFloat': 'from typing import SupportsFloat'})
    """
    if not text:
        return None, {}
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return None, {}
    owner = sys.modules.get(owner_module)
    bare = {name for name, obj in namespace.items() if owner is not None and getattr(owner, name, None) is obj}
    mapper = TypeMapper("", bare)
    mapped = ast.unparse(mapper.visit(_Unqualify(owner_module.split("."), bare).visit(tree)))
    if any(line.startswith("import ") and not _is_module(line[7:])
           for stmt in mapper.imports.values() for line in stmt.splitlines()):
        return None, {}
    return mapped, dict(mapper.imports)


class _Unqualify(ast.NodeTransformer):
    """Replace ``owner.Name`` by ``Name`` for the names in *bare*."""

    def __init__(self, owner: list[str], bare: set[str]) -> None:
        self.owner = owner
        self.bare = bare

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        parts = _dotted(node)
        n = len(self.owner)
        if parts and parts[:n] == self.owner and len(parts) == n + 1 and parts[-1] in self.bare:
            return ast.Name(id=parts[-1], ctx=ast.Load())
        return self.generic_visit(node)
