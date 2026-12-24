"""
Import analysis: scan the imports a source binds.
"""
from __future__ import annotations

import ast
import io
import re
import tokenize

from .astutil import iter_statements
from .harvest._nodes import catches_import_error, findable


def scan_import_statements(source: str | ast.Module) -> dict[str, str]:
    """Return ``{local_name: import_statement}`` for every import in *source*.

    Relative imports keep their dots.  ``from m import *`` is stored under the key ``"*"``.

    Parameters
    ----------
    source : str or ast.Module
        Source text or an already parsed module.

    Returns
    -------
    dict of str to str
        Local name to import statement; empty on :exc:`SyntaxError`.

    Examples
    --------
    >>> scan_import_statements("from demo import types\\nimport os")
    {'types': 'from demo import types', 'os': 'import os'}
    >>> scan_import_statements("from . import sub")
    {'sub': 'from . import sub'}
    """
    if isinstance(source, ast.Module):
        tree = source
    else:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return {}

    imports: dict[str, str] = {}
    superseded = _superseded_fallbacks(tree)
    for node in iter_statements(tree):
        if isinstance(node, ast.ImportFrom):
            module_str = "." * node.level + (node.module or "")
            if len(node.names) == 1 and node.names[0].name == "*":
                imports["*"] = f"from {module_str} import *"
                continue
            for alias in node.names:
                local = alias.asname or alias.name
                if local in superseded.get(id(node), ()):
                    continue
                stmt = f"from {module_str} import {alias.name}"
                if alias.asname:
                    stmt += f" as {alias.asname}"
                imports[local] = stmt
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if (alias.asname or alias.name).split(".")[0] in superseded.get(id(node), ()):
                    continue
                if alias.asname:
                    imports[alias.asname] = f"import {alias.name} as {alias.asname}"
                    continue
                add_module_import(imports, alias.name)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            module = _imported_by_call(node.value)
            if module is not None:
                local = node.targets[0].id
                imports.setdefault(local, f"import {module}" if module == local else f"import {module} as {local}")

    return imports


def _superseded_fallbacks(tree: ast.Module) -> dict[int, set[str]]:
    """``{id(import node): names}`` an ``except ImportError`` fallback imports that its ``try`` already imports from
    a package that can be found: the ``try`` import is what runs, as the harvest keeps it (kombu's
    ``from functools import cached_property`` over ``from cached_property import ...``)."""
    found: dict[int, set[str]] = {}
    for node in iter_statements(tree):
        if not isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            continue
        imported = {
            (a.asname or a.name).split(".")[0]
            for stmt in node.body if isinstance(stmt, (ast.Import, ast.ImportFrom)) and findable(stmt)
            for a in stmt.names
        }
        for handler in node.handlers if imported else ():
            if catches_import_error(handler):
                for stmt in handler.body:
                    if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                        found[id(stmt)] = imported
    return found


def add_module_import(imports: dict[str, str], module: str) -> None:
    """Record ``import module`` in *imports* under the name it binds, its top-level package; plain imports of the
    same package share that entry, one statement per line.

    Examples
    --------
    >>> imports = {}
    >>> add_module_import(imports, "numpy")
    >>> add_module_import(imports, "numpy.typing")
    >>> imports
    {'numpy': 'import numpy\\nimport numpy.typing'}
    """
    local, stmt = module.split(".")[0], f"import {module}"
    earlier = imports.get(local, "").split("\n")
    plain = earlier[0].startswith("import ") and " as " not in earlier[0]
    imports[local] = "\n".join([*earlier, stmt] if plain and stmt not in earlier else [stmt])


_IMPORT_CALLS = frozenset({"import_module", "importorskip", "__import__"})


def _imported_by_call(value: ast.expr) -> str | None:
    """The module a call such as ``importlib.import_module("json")`` or ``pytest.importorskip("numpy")`` binds.

    Examples
    --------
    >>> _imported_by_call(ast.parse('pytest.importorskip("numpy")', mode="eval").body)
    'numpy'
    >>> _imported_by_call(ast.parse('import_module(name)', mode="eval").body) is None
    True
    """
    if not isinstance(value, ast.Call) or not value.args:
        return None
    func = value.func
    name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
    first = value.args[0]
    if name not in _IMPORT_CALLS or not isinstance(first, ast.Constant) or not isinstance(first.value, str):
        return None
    module = first.value
    return module if module and not module.startswith(".") and all(p.isidentifier() for p in module.split("."))         else None


def code_only(body: str) -> str:
    """*body* without its comments, so a word in one (``# type: ignore[override]``) never pulls in an import.

    Strings are left whole (``Literal['#fff']``); text that does not tokenize is returned unchanged.

    Examples
    --------
    >>> code_only("x: int  # type: ignore[override]\\ny: Literal['#a']\\n")
    "x: int\\ny: Literal['#a']\\n"
    """
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(body).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return body
    lines = body.splitlines(keepends=True)
    for tok in reversed(tokens):
        if tok.type == tokenize.COMMENT:
            row, col = tok.start
            line = lines[row - 1]
            ending = line[len(line.rstrip("\r\n")):]
            lines[row - 1] = line[:col].rstrip() + ending
    return "".join(lines)


def defined_names(content: str) -> set[str]:
    """Return class, function and parameter names defined in the stub body.

    Parameters
    ----------
    content : str
        Stub text.

    Returns
    -------
    set of str
        Names introduced by ``class``, ``def``, ``type`` statements, parameters and top-level annotations or
        assignments.

    Examples
    --------
    >>> sorted(defined_names("class A: ...\\ndef f(x: int): ..."))
    ['A', 'f', 'x']
    """
    local: set[str] = set()
    local.update(re.findall(r'\bclass\s+(\w+)', content))
    local.update(re.findall(r'\bdef\s+(\w+)', content))
    local.update(re.findall(r'(?:[\(,]\s*)(\w+)\s*:', content))
    local.update(re.findall(r'^(\w+)\s*[:=]', content, re.MULTILINE))
    local.update(re.findall(r'^type\s+(\w+)', content, re.MULTILINE))
    return local
