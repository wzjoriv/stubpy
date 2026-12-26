"""
Classes a :pep:`681` ``dataclass_transform`` makes dataclass-like: through their metaclass, a base class or a
decorator function. Their annotated attributes are fields, whose defaults the stub keeps (``= ...``).
"""
from __future__ import annotations

import ast
from typing import Any

from stubpy.analysis.harvest.models import ClassInfo
from stubpy.resolve.static import ClassRef, FuncRef, static_mro
from stubpy.state.context import StubContext

from .._source.static import resolver_of
from ..decorators import decorator_base_name


def transformed(cls: type | None, info: ClassInfo | None, ctx: StubContext) -> bool:
    """True when a ``dataclass_transform`` applies to the class: its metaclass, a base class (not the class
    itself) or one of its decorators is marked.

    Examples
    --------
    >>> transformed(int, None, StubContext())
    False
    """
    if isinstance(cls, type) and any("__dataclass_transform__" in vars(k)
                                     for k in (*cls.__mro__[1:], *type(cls).__mro__)):
        return True
    module, index = ctx.source_module, ctx.source_index
    if info is None or module is None or index is None:
        return False
    if transform_decorators(info, ctx):
        return True
    resolver = resolver_of(index).names
    for i, klass in enumerate(static_mro(resolver, ClassRef(module, info))):
        if not isinstance(klass, ClassRef):
            continue
        if i and _marked(klass.info.decorators):
            return True
        for base in klass.info.bases:
            if base.startswith("metaclass=") and _marked_class(resolver, klass.module, base.partition("=")[2]):
                return True
    return False


def transform_decorators(info: ClassInfo | None, ctx: StubContext) -> list[str]:
    """The class's source decorators (no ``@``) whose callee is a ``dataclass_transform`` function, on the
    implementation or one of its overloads; the stub keeps them so checkers synthesize the fields' ``__init__``.

    Call arguments that are not literals are dropped (a stub cannot evaluate them), and so are the positional
    ones after the first such argument.

    Examples
    --------
    >>> transform_decorators(None, StubContext())
    []
    """
    module, index = ctx.source_module, ctx.source_index
    if info is None or module is None or index is None:
        return []
    resolver = resolver_of(index).names
    kept = []
    for d in info.decorators:
        text = d.strip().lstrip("@")
        ref = resolver.expression(module, text.partition("(")[0].strip(), None)
        if isinstance(ref, FuncRef) and any(_marked(f.decorators) for f in (ref.info, *ref.overloads)):
            kept.append(_literal_call(text))
    return kept


def _literal_call(text: str) -> str:
    """*text* with only its literal call arguments.

    Examples
    --------
    >>> _literal_call("reg.component('a', make(), frozen=True, key=k)")
    "reg.component('a', frozen=True)"
    """
    node = ast.parse(text, mode="eval").body
    if not isinstance(node, ast.Call):
        return text
    args = []
    for a in node.args:
        if not _literal(a):
            break
        args.append(a)
    keywords = [k for k in node.keywords if k.arg is not None and _literal(k.value)]
    return ast.unparse(ast.Call(func=node.func, args=args, keywords=keywords))


def _literal(node: ast.expr) -> bool:
    try:
        ast.literal_eval(node)
    except ValueError:
        return False
    return True


def _marked_class(resolver: Any, module: Any, text: str) -> bool:
    meta = resolver.expression(module, text, None)
    return isinstance(meta, ClassRef) and any(isinstance(k, ClassRef) and _marked(k.info.decorators)
                                              for k in static_mro(resolver, meta))


def _marked(decorators: list[str]) -> bool:
    return any(decorator_base_name(d) == "dataclass_transform" for d in decorators)
