"""
Annotations from a hand-written ``.pyi`` next to an extension module, used where the binding states no type.
"""
from __future__ import annotations

import ast
import re
import types
from pathlib import Path

from stubpy._constants import KW_ONLY, POS_KW, POS_ONLY, VAR_KW, VAR_POS
from stubpy.analysis import vfs
from stubpy.analysis.harvest import ClassInfo, ast_harvest
from stubpy.analysis.imports import scan_import_statements
from stubpy.analysis.loading import module_stem

from ..signatures import Param, Signature


def _sibling_text(module: types.ModuleType) -> str | None:
    """The text of the ``.pyi`` beside *module*'s file, or ``None``."""
    origin = getattr(module, "__file__", None)
    if not origin:
        return None
    stub = Path(origin).with_name(module_stem(Path(origin)) + ".pyi")
    try:
        return vfs.read_source(stub) if vfs.is_file(stub) else None
    except (OSError, ValueError):
        return None


def _sibling_tree(module: types.ModuleType) -> ast.Module | None:
    """The parsed ``.pyi`` beside *module*'s file, or ``None``."""
    text = _sibling_text(module)
    try:
        return ast.parse(text) if text is not None else None
    except (SyntaxError, ValueError):
        return None


def sibling_annotations(module: types.ModuleType) -> dict[str, str]:
    """``{qualified name: annotation}``: function / method / property returns and annotated class attributes.

    Empty when the module has no file or no readable stub beside it.
    """
    tree = _sibling_tree(module)
    found: dict[str, str] = {}
    returns: dict[str, set[str]] = {}
    if tree is not None:
        _collect(tree.body, "", found, returns)
    found.update({name: texts.pop() for name, texts in returns.items() if len(texts) == 1 and name not in found})
    return found


def sibling_variables(module: types.ModuleType) -> set[str]:
    """The module-level names the stub beside *module* declares as annotated variables (numpy's ``always_error:
    Final[_UFunc_Nin2_Nout1[...]]``): a callable object there is a value of that type, not a function."""
    tree = _sibling_tree(module)
    return {n.target.id for n in (tree.body if tree is not None else [])
            if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and _unqualified(n.annotation) is not None}


def sibling_aliases(module: types.ModuleType) -> dict[str, str]:
    """``{name: right-hand side}`` of the module-level type aliases in the stub beside *module*.

    Both ``X: TypeAlias = ...`` and ``type X = ...`` count.
    """
    tree = _sibling_tree(module)
    found: dict[str, str] = {}
    for node in tree.body if tree is not None else ():
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None                 and _last_name(node.annotation) == "TypeAlias":
            found[node.target.id] = ast.unparse(node.value)
        elif type(node).__name__ == "TypeAlias":
            found[node.name.id] = ast.unparse(node.value)  # type: ignore[attr-defined]
    return found


_TYPE_PARAM_KINDS = ("TypeVar", "ParamSpec", "TypeVarTuple")


def sibling_typevars(module: types.ModuleType) -> dict[str, tuple[str, str]]:
    """``{name: (kind, declaration)}`` for the module-level ``T = TypeVar(...)`` (or ``ParamSpec`` /
    ``TypeVarTuple``) assignments in the stub beside *module*; empty without one."""
    tree = _sibling_tree(module)
    found: dict[str, tuple[str, str]] = {}
    for node in tree.body if tree is not None else ():
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Call) and (kind := _last_name(node.value.func)) in _TYPE_PARAM_KINDS):
            found[node.targets[0].id] = (kind, ast.unparse(node.value))
    return found


def sibling_classes(module: types.ModuleType) -> dict[str, ClassInfo]:
    """The module-level classes the stub beside *module* declares, by name; empty without one.

    A binding may never bind some of its types as module attributes (Pillow's ``_imaging.ImagingCore``, the type
    of the objects its functions return), while the stub declares them for other modules to annotate with.
    """
    text = _sibling_text(module)
    try:
        return {c.name: c for c in ast_harvest(text).classes} if text is not None else {}
    except (SyntaxError, ValueError):
        return {}


def sibling_bases(module: types.ModuleType) -> dict[str, list[str]]:
    """``{qualified class name: base texts}`` for each class the stub beside *module* declares; empty without one."""
    tree = _sibling_tree(module)
    found: dict[str, list[str]] = {}
    pending = [(node, "") for node in tree.body] if tree is not None else []
    while pending:
        node, prefix = pending.pop()
        if isinstance(node, ast.ClassDef):
            found[prefix + node.name] = [ast.unparse(b) for b in node.bases]
            pending.extend((child, f"{prefix}{node.name}.") for child in node.body)
    return found


def sibling_signatures(module: types.ModuleType) -> dict[str, Signature]:
    """``{qualified name: signature}`` for each function / method the stub beside *module* declares once.

    Names the stub ``@overload``s, and property setters / deleters, are left out; empty without a stub.
    """
    tree = _sibling_tree(module)
    found: dict[str, Signature] = {}
    seen: set[str] = set()
    pending = [(node, "") for node in tree.body] if tree is not None else []
    while pending:
        node, prefix = pending.pop()
        if isinstance(node, ast.ClassDef):
            pending.extend((child, f"{prefix}{node.name}.") for child in node.body)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not _accessor(node):
            qualified = prefix + node.name
            if qualified in seen:
                found.pop(qualified, None)
                continue
            seen.add(qualified)
            found[qualified] = _signature(node)
    return found


def sibling_params(module: types.ModuleType) -> dict[str, dict[str, str]]:
    """``{qualified name: {parameter: annotation}}`` for each function / method the stub declares once.

    Parameters are keyed ``name``, ``*name`` or ``**name``; names the stub ``@overload``s are left out.
    """
    return {name: {_STARS.get(p.kind, "") + p.name: p.annotation for p in sig.params if p.annotation is not None}
            for name, sig in sibling_signatures(module).items()}


_STARS = {VAR_POS: "*", VAR_KW: "**"}


_TYPE_IGNORE = re.compile(r"#\s*type:\s*ignore(?:\[[^\]]*\])?")


def sibling_ignores(module: types.ModuleType) -> dict[str, str]:
    """``{qualified name: "# type: ignore[...]"}`` for each ``def`` the stub beside *module* marks on its first line."""
    tree = _sibling_tree(module)
    if tree is None:
        return {}
    lines = (_sibling_text(module) or "").splitlines()
    found: dict[str, str] = {}
    pending = [(node, "") for node in tree.body]
    while pending:
        node, prefix = pending.pop()
        if isinstance(node, ast.ClassDef):
            pending.extend((child, f"{prefix}{node.name}.") for child in node.body)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and 0 < node.lineno <= len(lines):
            if (ignore := _TYPE_IGNORE.search(lines[node.lineno - 1])) is not None:
                found.setdefault(prefix + node.name, ignore.group(0))
    return found


def sibling_imports(module: types.ModuleType) -> dict[str, str]:
    """``{bound name: import statement}`` for the imports in the stub beside *module*; empty without one."""
    tree = _sibling_tree(module)
    return scan_import_statements(tree) if tree is not None else {}


def _collect(body: list[ast.stmt], prefix: str, found: dict[str, str], returns: dict[str, set[str]]) -> None:
    """Fill *found* with attribute types and *returns* with each function's return texts (overloads give several)."""
    for node in body:
        if isinstance(node, ast.ClassDef):
            _collect(node.body, f"{prefix}{node.name}.", found, returns)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            if not _accessor(node):
                returns.setdefault(prefix + node.name, set()).add(ast.unparse(node.returns))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            annotation = _unqualified(node.annotation)
            if annotation is not None:
                found.setdefault(prefix + node.target.id, ast.unparse(annotation))


def _accessor(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether *node* is a ``@x.setter`` / ``@x.deleter``."""
    return any(isinstance(d, ast.Attribute) and d.attr in ("setter", "deleter") for d in node.decorator_list)


def _signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> Signature:
    """*node*'s parameters (names, kinds, annotations, defaults) and return annotation."""
    args = node.args
    positional = [*args.posonlyargs, *args.args]
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
    named = [(a, POS_ONLY if i < len(args.posonlyargs) else POS_KW, d) for i, (a, d) in enumerate(zip(positional, defaults, strict=True))]
    named += [(args.vararg, VAR_POS, None)] if args.vararg else []
    named += [(a, KW_ONLY, d) for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True)]
    named += [(args.kwarg, VAR_KW, None)] if args.kwarg else []
    params = tuple(Param(a.arg, kind, ast.unparse(a.annotation) if a.annotation is not None else None,
                         ast.unparse(d) if d is not None else None) for a, kind, d in named)
    return Signature(params, ast.unparse(node.returns) if node.returns is not None else None)


def _unqualified(node: ast.expr) -> ast.expr | None:
    """The type inside ``Final[...]`` / ``ClassVar[...]``; ``None`` for a bare ``Final`` (no type stated).

    Examples
    --------
    >>> ast.unparse(_unqualified(ast.parse("Final[np.ufunc]", mode="eval").body))
    'np.ufunc'
    >>> _unqualified(ast.parse("Final", mode="eval").body) is None
    True
    """
    if isinstance(node, ast.Subscript) and _last_name(node.value) in ("Final", "ClassVar"):
        return _unqualified(node.slice)
    return None if _last_name(node) in ("Final", "ClassVar") else node


def _last_name(node: ast.expr) -> str:
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")
