"""
Import header assembly for a generated stub.
"""
from __future__ import annotations

import re

from stubpy.analysis.imports import code_only
from stubpy.state.context import StubContext

from ._stubtext.imports import ImportSet

_WORD_RE = re.compile(r"\b[A-Za-z_]\w*\b")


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
    imports.retarget(ctx.config.target_version)
    return imports.lines()
