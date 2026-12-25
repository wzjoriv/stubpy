"""
Formatting of a single parameter as stub text.
"""
from __future__ import annotations

import ast
import builtins
import dataclasses
import inspect
import re
from typing import Any

from stubpy._constants import TYPING_CANDIDATES
from stubpy.analysis.typeexpr import admits_none
from stubpy.resolve import function_info_of
from stubpy.resolve.static import InferredType
from stubpy.state.context import StubContext

from ..typetext import MemberKind, MemberType, SourceText, TypeText, accept, render_type
from .defaults import NonLiteralDefault, default_to_str, module_attribute_default
from .source import raw_text, signature_text

_INITVAR_RE = re.compile(r"^(?:dataclasses\.)?InitVar\[(.*)\]$")
def raw_key(param: inspect.Parameter) -> str:
    """Return the source-annotation key of *param*: its name, ``*args`` or ``**kwargs``."""
    if param.kind == inspect.Parameter.VAR_POSITIONAL:
        return f"*{param.name}"
    if param.kind == inspect.Parameter.VAR_KEYWORD:
        return f"**{param.name}"
    return param.name


def unwrap_initvar(annotation: Any) -> Any:
    """Return ``T`` for ``InitVar[T]`` (an object, or the text Python 3.10 leaves unevaluated); else *annotation*."""
    if isinstance(annotation, dataclasses.InitVar):
        return annotation.type
    if isinstance(annotation, str):
        match = _INITVAR_RE.match(annotation.strip())
        if match:
            return match.group(1)
    return annotation


def _outside_subscripts(node: ast.AST) -> list[ast.AST]:
    """*node* and its descendants, not looking inside a subscript's brackets (where tuples are fine)."""
    found = [node]
    for child in ast.iter_child_nodes(node):
        if not (isinstance(node, ast.Subscript) and child is node.slice):
            found += _outside_subscripts(child)
    return found


def literal_strings(text: str) -> str:
    """Wrap each bare string in a docstring type in ``Literal`` (``bool | "auto"`` gives ``bool | Literal['auto']``).

    A bare string in an annotation is a forward reference to a name, not a value.

    Examples
    --------
    >>> literal_strings('bool | "auto"'), literal_strings("Literal['a'] | int")
    ("bool | Literal['auto']", "Literal['a'] | int")
    """
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return text

    class _Wrap(ast.NodeTransformer):
        def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
            head = node.value
            name = head.attr if isinstance(head, ast.Attribute) else getattr(head, "id", "")
            return node if name in ("Literal", "Annotated") else self.generic_visit(node)

        def visit_Constant(self, node: ast.Constant) -> ast.AST:
            if not isinstance(node.value, str):
                return node
            return ast.Subscript(value=ast.Name(id="Literal", ctx=ast.Load()), slice=node, ctx=ast.Load())

    new = _Wrap().visit(tree)
    return ast.unparse(new) if ast.dump(new) != ast.dump(ast.parse(text, mode="eval")) else text


def is_plain_annotation(text: str) -> bool:
    """Return ``True`` when *text* is an annotation built only from builtins, ``typing`` names and ``None``.

    Docstring types of other callables are taken only when they pass.

    Examples
    --------
    >>> is_plain_annotation("list[int] | None"), is_plain_annotation("array-like")
    (True, False)
    >>> is_plain_annotation("dict[str, int]"), is_plain_annotation("None | (int, int)")
    (True, False)
    """
    tree = _annotation_tree(text)
    return tree is not None and all(hasattr(builtins, node.id) or node.id in TYPING_CANDIDATES
                                    for node in ast.walk(tree) if isinstance(node, ast.Name))


def _annotation_tree(text: str) -> ast.Expression | None:
    """*text* parsed, when it is shaped like an annotation: names, dotted names, subscripts, ``|`` and constants."""
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return None
    if any(isinstance(n, (ast.Tuple, ast.List)) for n in _outside_subscripts(tree.body)):
        return None
    allowed = (ast.Expression, ast.Name, ast.Attribute, ast.Subscript, ast.BinOp, ast.BitOr, ast.Tuple, ast.List,
               ast.Load, ast.Constant)
    return tree if all(isinstance(node, allowed) for node in ast.walk(tree)) else None


def documented_type(text: str, ctx: StubContext) -> TypeText | None:
    """A docstring type as a stub annotation: kept only when it is shaped like one and every name in it binds in
    the stub (see :func:`~stubpy.emit.typetext.render_type`); ``None`` otherwise, for a ``# type:`` comment.

    Examples
    --------
    >>> documented_type("list[int] | None", StubContext()).text, documented_type("Gone", StubContext())
    ('list[int] | None', None)
    """
    if _annotation_tree(text) is None:
        return None
    return render_type(MemberType(MemberKind.PARAM, fallback=SourceText(text)), ctx, order=("fallback",))


def _source_default_text(param: inspect.Parameter, owner: Any, ctx: StubContext) -> str | None:
    """Return the source text of an evaluated default that reads a module attribute (``os.sep``)."""
    if owner is None or param.default is inspect.Parameter.empty or isinstance(param.default, NonLiteralDefault):
        return None
    info = function_info_of(owner)
    raw = next((rp.default_repr for rp in info.raw_params if rp.name == param.name), None) if info else None
    return module_attribute_default(raw, getattr(owner, "__globals__", None), ctx)


def _leaves_out_none(text: str, runtime: Any, ctx: StubContext) -> bool:
    """True when the type *text* of a parameter defaulting to ``None`` is known not to take ``None``: by its
    runtime annotation, else (no import) when each member of its union is a builtin, a class the module defines or
    a class its imports reach.
    An alias stubpy cannot see into (``PaintValue``, a union that holds ``None``) is left as written."""
    if admits_none(text):
        return False
    if runtime is not inspect.Parameter.empty and not isinstance(runtime, str):
        return not _runtime_admits_none(runtime)
    try:
        node = ast.parse(text, mode="eval").body
    except SyntaxError:
        return False
    table = ctx.symbol_table
    members: list[ast.expr] = []
    pending: list[ast.expr] = [node]
    while pending:
        part = pending.pop()
        if isinstance(part, ast.BinOp) and isinstance(part.op, ast.BitOr):
            pending += [part.left, part.right]
        else:
            members.append(part.value if isinstance(part, ast.Subscript) else part)

    def known_class(member: ast.expr) -> bool:
        if isinstance(member, ast.Name):
            if isinstance(getattr(builtins, member.id, None), type):
                return True
            found = table.get(member.id, hidden=True) if table is not None else None
            if type(found).__name__ == "ClassSymbol":
                return True
        elif not isinstance(member, ast.Attribute):
            return False
        return _imported_class(ast.unparse(member), ctx)

    return all(known_class(m) for m in members)


def _imported_class(name: str, ctx: StubContext) -> bool:
    """True when *name* reaches a class through the module's imports: one the source index holds, or a standard
    library class (``Decimal``, ``datetime.date``); an alias that may hold ``None`` is neither."""
    from stubpy.resolve.static import ClassRef, stdlib_object

    from .._source.static import resolver_of

    module, index = ctx.source_module, ctx.source_index
    if module is None or index is None:
        return False
    if isinstance(resolver_of(index).names.expression(module, name, None), ClassRef):
        return True
    return isinstance(stdlib_object(module, name), type)


def _runtime_admits_none(annotation: Any) -> bool:
    """True when the annotation object takes ``None`` (``Optional``, a union with ``None``, ``Any``, ``object``) or
    is something stubpy cannot judge (a ``TypeVar``, a forward reference)."""
    import types
    import typing

    if annotation is None or annotation is type(None) or annotation is Any or annotation is object:
        return True
    origin = typing.get_origin(annotation)
    if origin is typing.Annotated:
        return _runtime_admits_none(typing.get_args(annotation)[0])
    if origin is typing.Union or origin is types.UnionType:
        return any(_runtime_admits_none(a) for a in typing.get_args(annotation))
    return not isinstance(annotation, type) and origin is None


def format_param(
    param: inspect.Parameter,
    hints: dict[str, Any],
    ctx: StubContext,
    raw_ann_override: str | None = None,
    docstring_type: str | None = None,
    inferred_type: str | None = None,
    inherited: TypeText | None = None,
) -> str:
    """Format *param* as ``name: Type = default`` (or ``*name`` / ``**name``).

    The annotation is the source text (the owner's, else *raw_ann_override*)
    when every name in it binds, else the evaluated one from *hints* or
    ``param.annotation`` (see :func:`~.source.signature_text`).  Without one,
    a *docstring_type* is used as a real annotation when its names bind (see
    :func:`documented_type`), else appended as a ``# type:`` comment; then an
    *inherited* type (a base method's, see :mod:`~stubpy.emit._defs.inherited`);
    only without either is *inferred_type* (the default's type) used.
    With a comment the signature is laid out one parameter per line, so the
    comment never swallows code.

    Examples
    --------
    >>> p = inspect.Parameter("x", inspect.Parameter.POSITIONAL_OR_KEYWORD,
    ...                       annotation=int, default=0)
    >>> format_param(p, {}, StubContext())
    'x: int = 0'
    """
    name = param.name
    owner = getattr(hints, "owner", None)
    default_str = _source_default_text(param, owner, ctx) or default_to_str(param.default, ctx)

    key = getattr(hints, "source_names", {}).get(raw_key(param), raw_key(param))
    text = raw_text(owner, key) if owner is not None else None
    home = getattr(owner, "__globals__", None) if owner is not None else ctx.module_namespace
    runtime = unwrap_initvar(hints.get(name, param.annotation))
    if isinstance(runtime, InferredType):
        inferred_type, runtime = inferred_type or str(runtime), inspect.Parameter.empty
    if text is None and not isinstance(runtime, str):
        text = raw_ann_override
    ann_str = signature_text(MemberKind.PARAM, unwrap_initvar(text) if text else None, home, ctx, runtime=runtime,
                             fallback=None if docstring_type or inherited else inferred_type, owner=owner)

    if ann_str and param.default is None and _leaves_out_none(ann_str, runtime, ctx):
        ann_str += " | None"  # ``parent: Node = None`` (implicit Optional, which type checkers reject); Cython too
    doc_comment = ""
    if not ann_str and docstring_type:
        docstring_type = literal_strings(docstring_type)
        ann_str = accept(documented_type(docstring_type, ctx), ctx) or ""
        if ann_str and param.default is None and not admits_none(ann_str):
            ann_str += " | None"
        elif not ann_str:
            doc_comment = f"  # type: {docstring_type}"
    if not ann_str and inherited is not None:
        ann_str = accept(inherited, ctx) or ""

    if param.kind == inspect.Parameter.VAR_POSITIONAL:
        return f"*{name}" + (f": {ann_str}" if ann_str else "") + doc_comment
    if param.kind == inspect.Parameter.VAR_KEYWORD:
        return f"**{name}" + (f": {ann_str}" if ann_str else "") + doc_comment

    if not ann_str:
        return name + (f"={default_str}" if default_str else "") + doc_comment
    return f"{name}: {ann_str}" + (f" = {default_str}" if default_str else "") + doc_comment
