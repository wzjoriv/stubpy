"""
Whether a base of a live class declares a member, so a subclass stub inherits the declaration.
"""
from __future__ import annotations

import ast
import functools
import inspect
import textwrap

from stubpy.resolve import get_own_annotations


def declared_in_bases(cls: type, name: str, runtime_only: bool) -> bool:
    """Whether a base of *cls* declares *name*, so its stub's declaration is inherited.

    A base declares a name it annotates (in its source too, when a metaclass drops the runtime annotations),
    and a value it holds when *cls* gained *name* only at runtime or the base belongs to another package
    (whose stub may declare it ``ClassVar``).
    """
    package = cls.__module__.partition(".")[0]
    for base in cls.__mro__[1:-1]:
        if name in get_own_annotations(base) or name in source_annotations(base):
            return True
        if name in vars(base) and (runtime_only or base.__module__.partition(".")[0] != package):
            return True
    return False


@functools.cache
def source_annotations(cls: type) -> frozenset[str]:
    """The names the body of *cls* annotates when its runtime annotations are empty (a metaclass dropped them).

    Examples
    --------
    >>> source_annotations(int)
    frozenset()
    """
    if get_own_annotations(cls) or cls.__module__ == "builtins":
        return frozenset()
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
    except (OSError, TypeError, SyntaxError, IndentationError):
        return frozenset()
    body = tree.body[0].body if tree.body and isinstance(tree.body[0], ast.ClassDef) else []
    return frozenset(node.target.id for node in body
                     if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name))
