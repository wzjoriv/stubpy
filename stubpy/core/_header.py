"""
Import header assembly for a generated stub.
"""
from __future__ import annotations

import re
import sys

from stubpy.analysis.imports import code_only
from stubpy.state.context import StubContext

from ._stubtext.imports import ImportSet

_WORD_RE = re.compile(r"\b[A-Za-z_]\w*\b")
_DOTTED_RE = re.compile(r"(?<![\w.])[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")


def build_header(
    body: str,
    ctx: StubContext,
    reexports: list[str] | None = None,
    exclude: set[str] | frozenset[str] = frozenset(),
) -> list[str]:
    """Return the import lines a stub *body* needs.

    The module's re-exports and star imports come first; then the import behind each recorded binding
    (``ctx.bindings``) whose root the body's code uses.  A name bound by an earlier import is never bound
    again.  Names from one module share one sorted line; absolute modules come before relative ones.
    Names in *exclude* (bound inside version branches) are never imported here.

    Parameters
    ----------
    body : str
        The stub text the imports must serve.
    ctx : StubContext
        Run state: the recorded bindings and the target Python version.
    reexports : list of str, optional
        Import statements for the module's re-exports and star imports.  Defaults to ``None``.
    exclude : set of str, optional
        Names bound inside version branches.  Defaults to an empty set.

    Returns
    -------
    list of str
        The import lines, sorted and grouped per module.

    Examples
    --------
    >>> from stubpy.emit.typetext import Binder
    >>> from stubpy.state.context import StubContext
    >>> ctx = StubContext()
    >>> Binder(ctx).record_import("Optional", "from typing import Optional")
    >>> Binder(ctx).record_import("Any", "from typing import Any")
    >>> build_header("x: Optional[int]  # Any\\n", ctx)
    ['from typing import Optional']
    """
    imports = ImportSet()
    for stmt in reexports or []:
        imports.add(stmt)
    words = set(_WORD_RE.findall(code_only(body)))
    for root, binding in ctx.bindings.items():
        first = root.split(".")[0]
        if binding.statement and first in words and first not in exclude:
            imports.add(binding.statement)
    for stmt in _submodule_imports(code_only(body), imports, ctx):
        imports.add(stmt)
    imports.retarget(ctx.config.target_version)
    return imports.lines()


def _submodule_imports(code: str, imports: ImportSet, ctx: StubContext) -> list[str]:
    """``import a.b.c`` for each ``a.b.c.Name`` the code writes whose root an ``import a.x`` binds but whose
    submodule no import reaches: ``import numba.core.inline_closurecall`` does not make ``numba.core.compiler``
    an attribute a type checker knows."""
    plain = imports.plain_modules()
    if not plain:
        return []
    covered = {".".join(m.split(".")[:k]) for m in plain for k in range(1, m.count(".") + 2)}
    roots = {m.split(".")[0] for m in plain} - set(getattr(sys, "stdlib_module_names", ()))  # typeshed binds those
    found: list[str] = []
    for ref in sorted(set(_DOTTED_RE.findall(code))):
        parts = ref.split(".")
        if parts[0] not in roots:
            continue
        for k in range(len(parts) - 1, 1, -1):  # the longest prefix that is a module, below the root
            module = ".".join(parts[:k])
            if module in covered:
                break
            if _is_module(module, ctx):
                found.append(f"import {module}")
                covered.update(".".join(parts[:j]) for j in range(1, k + 1))
                break
    return found


def _is_module(name: str, ctx: StubContext) -> bool:
    """True when *name* is a module: loaded, or a file the source index finds (nothing is imported to tell)."""
    if name in sys.modules:
        return True
    index, here = ctx.source_index, ctx.source_module
    return index is not None and here is not None and index.import_path(here, name) is not None
