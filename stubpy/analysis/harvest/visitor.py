"""
The AST pre-pass: collect structural metadata without executing the module.
"""
from __future__ import annotations

import ast
import re

from stubpy.analysis.astutil import (
    catches_import_error,
    findable,
    guarded_body,
    is_version_test,
    taken_branches,
    taken_index,
    version_chain,
)

from ._classes import harvest_class
from ._directives import extract_all, extract_all_call, extract_all_extension, has_ignore_directive
from ._functions import harvest_function, harvest_function_node
from ._hints import HintNames, hint_names
from ._literals import infer_type_from_literal
from ._nodes import (
    is_implicit_alias,
    is_main_guard,
    type_params,
    typevar_call_kind,
    unparse,
)
from ._part_models import VersionBlock
from .models import ASTSymbols, ClassInfo, FromCall, FunctionInfo, ImportInfo, TypeVarInfo, VariableInfo

__all__ = ["ASTHarvester", "ast_harvest", "harvest_function"]

class ASTHarvester(ast.NodeVisitor):
    """Collect top-level classes, functions, variables and type declarations from source.

    Bodies of top-level ``if`` / ``try`` / ``with`` statements are visited
    too, so ``if TYPE_CHECKING:`` blocks are harvested; an ``if`` whose test
    a type checker evaluates statically (``TYPE_CHECKING``,
    ``sys.version_info``, ``sys.platform``) only contributes its taken branch.
    With *version_branches*, every branch of a ``sys.version_info`` /
    ``sys.platform`` test is harvested instead, each definition tagged with
    its ``branch``.

    Parameters
    ----------
    source : str
        Python source text.
    tree : ast.Module, optional
        The already parsed *source*, to avoid parsing it twice. Defaults to None.
    version_branches : bool, optional
        Harvest every branch of version and platform tests. Defaults to False.

    See Also
    --------
    ast_harvest : One-call wrapper around this class.

    Examples
    --------
    >>> ASTHarvester("X = 1").harvest().variables[0].name
    'X'
    """

    def __init__(self, source: str, tree: ast.Module | None = None, version_branches: bool = False) -> None:
        self._source = source
        self._tree = tree
        self._branches = version_branches
        self._hint_names = HintNames()
        self.result = ASTSymbols()
        self._all_mutators: set[str] = set()
        self._known: dict[str, str] = {}  # module constants typed so far, for constants built from them
        self._shadowed: frozenset[str] = frozenset()

    def harvest(self) -> ASTSymbols:
        """Parse the source (unless a tree was given) and return the populated :class:`ASTSymbols`.

        Sets ``skip_file`` when an ignore directive is present.

        Returns
        -------
        ASTSymbols
            The harvested metadata; empty on :exc:`SyntaxError`.

        Examples
        --------
        >>> ASTHarvester("def f(): ...").harvest().functions[0].name
        'f'
        """
        if has_ignore_directive(self._source):
            self.result.skip_file = True
            return self.result

        tree = self._tree
        if tree is None:
            try:
                tree = ast.parse(self._source)
            except SyntaxError:
                return self.result
        self._hint_names = hint_names(tree)
        self._shadowed = _builtins_rebound(tree)
        self.result.bound_names = _module_bound_names(tree)
        for child in guarded_body(tree.body):  # trio's ``assert not TYPE_CHECKING or sys.platform == "linux"``
            self.visit(child)
        lines = self._source.splitlines()
        _note_type_ignores(lines, self.result.functions, self.result.classes, self.result.variables)
        _note_import_ignores(lines, self.result.imports)
        return self.result

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Harvest a top-level class.

        Parameters
        ----------
        node : ast.ClassDef
            The class definition.
        """
        self.result.classes.append(harvest_class(node, self._hint_names, self._branches))

    def visit_Import(self, node: ast.Import) -> None:
        """Record ``import a.b [as c]``.

        Parameters
        ----------
        node : ast.Import
            The import statement.
        """
        for alias in node.names:
            self.result.imports.append(ImportInfo(None, alias.name, alias.asname, node.lineno))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Record ``from .mod import name [as alias]``, keeping the relative dots.

        Parameters
        ----------
        node : ast.ImportFrom
            The import statement.
        """
        module = "." * node.level + (node.module or "")
        for alias in node.names:
            self.result.imports.append(ImportInfo(module, alias.name, alias.asname, node.lineno))

    def visit_Delete(self, node: ast.Delete) -> None:
        """Forget names removed by a top-level ``del``.

        Parameters
        ----------
        node : ast.Delete
            The ``del`` statement.
        """
        names = {t.id for t in node.targets if isinstance(t, ast.Name)}
        if not names:
            return
        r = self.result
        r.deleted_classes += [c for c in r.classes if c.name in names and not c.branch]
        r.classes = [c for c in r.classes if c.name not in names]
        r.functions = [f for f in r.functions if f.name not in names]
        r.variables = [v for v in r.variables if v.name not in names]
        r.typevar_decls = [t for t in r.typevar_decls if t.name not in names]
        r.deleted_imports += [i for i in r.imports if i.local in names]
        r.imports = [i for i in r.imports if i.local not in names]

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Harvest a top-level function.

        Parameters
        ----------
        node : ast.FunctionDef
            The function definition.
        """
        self.result.functions.append(self._function(node))
        if any(isinstance(n, ast.Name) and n.id == "__all__" for n in ast.walk(node)):
            self._all_mutators.add(node.name)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Harvest a top-level async function.

        Parameters
        ----------
        node : ast.AsyncFunctionDef
            The async function definition.
        """
        self.result.functions.append(self._function(node))

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool | None = None) -> FunctionInfo:
        return harvest_function_node(node, self._hint_names, is_async)

    def visit_Assign(self, node: ast.Assign) -> None:
        """Harvest ``__all__``, TypeVar-style calls, implicit aliases and plain variables.

        Parameters
        ----------
        node : ast.Assign
            The assignment statement.
        """
        all_items = extract_all(node)
        if all_items is not None:
            self.result.all_exports, self.result.all_spliced = all_items
            return

        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target_name = node.targets[0].id
            kind = typevar_call_kind(node.value)
            if kind or is_implicit_alias(node.value) or self._is_class_alias(node.value):
                self.result.typevar_decls.append(TypeVarInfo(
                    name=target_name,
                    lineno=node.lineno,
                    kind=kind or "TypeAlias",
                    source_str=unparse(node.value) or "",
                ))
                return

        for target in node.targets:
            places = _call_places(target, node.value)
            for name, value in _unpacked(target, node.value):
                self._add_variable(name, node.lineno, value, places.get(name))

    def _add_variable(self, name: str, lineno: int, value: ast.expr | None, call: FromCall | None = None) -> None:
        inferred = infer_type_from_literal(value, self._known) if value is not None else None
        if inferred is None and value is not None:
            inferred = _constructed(value, self._shadowed)
        self.result.variables.append(VariableInfo(
            name=name,
            lineno=lineno,
            annotation_str=None,
            value_repr=unparse(value) if value is not None else None,
            inferred_type_str=inferred,
            call=call,
        ))
        if inferred in ("str", "bytes", "int", "float"):
            self._known[name] = inferred
        else:
            self._known.pop(name, None)

    def _is_class_alias(self, value: ast.expr | None) -> bool:
        """``True`` for ``Alias = Name`` where ``Name`` is a CamelCase class defined or imported in the module, or a
        type alias defined earlier in it."""
        if not isinstance(value, ast.Name):
            return False
        if value.id in {t.name for t in self.result.typevar_decls if t.kind == "TypeAlias"}:
            return True  # KeyT = _StringLikeT: an alias of an alias is an alias
        bare = value.id.lstrip("_")  # _Query (an alias imported under a private name) is CamelCase too
        if not bare[:1].isupper() or (len(bare) > 1 and bare.isupper()):
            return False
        return value.id in {c.name for c in self.result.classes} | {i.local for i in self.result.imports}

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        """Extend ``__all__`` with ``__all__ += [...]``.

        Parameters
        ----------
        node : ast.AugAssign
            The augmented assignment.
        """
        if not (isinstance(node.target, ast.Name) and node.target.id == "__all__"):
            return
        self._extend_all(extract_all_extension(node))

    def visit_Expr(self, node: ast.Expr) -> None:
        """Follow ``__all__.extend(...)`` / ``.append("x")``; a call to a module function that touches ``__all__``
        makes it dynamic.

        Parameters
        ----------
        node : ast.Expr
            The expression statement.
        """
        change = extract_all_call(node)
        if change is not None:
            self._extend_all(change or None)
        elif isinstance(node.value, ast.Call) and getattr(node.value.func, "id", None) in self._all_mutators:
            self._extend_all(None)  # numpy's extend_all(module) appends to the global __all__

    def visit_For(self, node: ast.For) -> None:
        """A loop that touches ``__all__`` (``for m in mods: __all__.extend(m.__all__)``) makes it dynamic.

        Parameters
        ----------
        node : ast.For
            The loop.
        """
        if any(isinstance(n, ast.Name) and n.id == "__all__" for n in ast.walk(node)):
            self._extend_all(None)

    def _extend_all(self, extra: tuple[list[str], list[str]] | None) -> None:
        """Add *extra* to ``__all__``, or mark it dynamic when the change could not be read."""
        if self.result.all_exports is None:
            return
        if extra is None:
            self.result.all_dynamic = True
            return
        self.result.all_exports = self.result.all_exports + extra[0]
        self.result.all_spliced = self.result.all_spliced + extra[1]

    def visit_TypeAlias(self, node: ast.AST) -> None:
        """Harvest a Python 3.12+ ``type Name = ...`` statement.

        Parameters
        ----------
        node : ast.AST
            The ``ast.TypeAlias`` node.
        """
        name_node = getattr(node, "name", None)
        value_node = getattr(node, "value", None)
        if name_node is None or not hasattr(name_node, "id"):
            return
        self.result.typevar_decls.append(TypeVarInfo(
            name=name_node.id,
            lineno=getattr(node, "lineno", 0),
            kind="TypeAlias",
            source_str=unparse(value_node) or "",
            type_params=type_params(node),
        ))

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        """Harvest ``Name: TypeAlias = ...`` as an alias and other annotated assignments as variables.

        Parameters
        ----------
        node : ast.AnnAssign
            The annotated assignment.
        """
        if not isinstance(node.target, ast.Name):
            return
        all_items = extract_all(node)
        if all_items is not None:
            self.result.all_exports, self.result.all_spliced = all_items
            return
        name = node.target.id
        ann_str = unparse(node.annotation)

        if (ann_str or "").rpartition(".")[2] == "TypeAlias":
            self.result.typevar_decls.append(TypeVarInfo(
                name=name,
                lineno=node.lineno,
                kind="TypeAlias",
                source_str=(unparse(node.value) if node.value else "") or "",
            ))
            return

        self.result.variables.append(VariableInfo(
            name=name,
            lineno=node.lineno,
            annotation_str=ann_str,
            value_repr=unparse(node.value) if node.value else None,
        ))

    def visit_If(self, node: ast.If) -> None:
        """Visit the branch(es) a type checker considers, skipping the body of ``if __name__ == "__main__"``.

        Parameters
        ----------
        node : ast.If
            The ``if`` statement.
        """
        if is_main_guard(node.test):
            children = node.orelse
        elif self._branches and is_version_test(node.test):
            self._version_block(node)
            return
        else:
            children = taken_branches(node)
            test = node.test
            name = test.id if isinstance(test, ast.Name) else test.attr if isinstance(test, ast.Attribute) else ""
            if name == "TYPE_CHECKING" and node.body:
                self.result.type_checking_lines.append((node.body[0].lineno, node.body[-1].end_lineno or node.lineno))
        for child in children:
            self.visit(child)

    def _version_block(self, node: ast.If) -> None:
        """Visit every branch of a version ``if``, tagging what each defines with its branch."""
        chain = version_chain(node)
        block = VersionBlock(node.lineno, [unparse(t) for t, _ in chain], taken_index([t for t, _ in chain]))
        for index, (_, body) in enumerate(chain):
            r = self.result
            lists = (r.classes, r.functions, r.variables, r.typevar_decls, r.imports)
            before = [len(items) for items in lists]
            for child in body:
                self.visit(child)
            r = self.result
            for items, start in zip((r.classes, r.functions, r.variables, r.typevar_decls, r.imports), before,
                                    strict=True):
                for item in items[start:]:
                    item.branch = ((block, index), *item.branch)

    def visit_Try(self, node: ast.Try) -> None:
        """Visit every block of a top-level ``try``.

        In the optional-import pattern (``try: from x import y`` /
        ``except ImportError: <fallback y>``) the fallback definitions of the
        imported names are dropped when ``x`` is installed: the stub keeps
        the import.  When ``x`` cannot be found the fallback is what runs,
        so it stays.

        Parameters
        ----------
        node : ast.Try
            The ``try`` statement.
        """
        for child in node.body + node.orelse + node.finalbody:  # type: ignore[attr-defined]
            self.visit(child)
        imported = {
            (a.asname or a.name).split(".")[0]
            for stmt in node.body if isinstance(stmt, (ast.Import, ast.ImportFrom)) and findable(stmt)
            for a in stmt.names
        }
        for handler in node.handlers:
            fallback = imported if catches_import_error(handler) else set()
            before = self._counts()
            for child in handler.body:
                self.visit(child)
            if fallback:
                self._drop_since(before, fallback)

    def _counts(self) -> tuple[int, int, int, int, int]:
        r = self.result
        return len(r.classes), len(r.functions), len(r.variables), len(r.typevar_decls), len(r.imports)

    def _drop_since(self, before: tuple[int, int, int, int, int], names: set[str]) -> None:
        """Remove the definitions and imports of *names* added after the *before* counts (an ``except ImportError``
        fallback that imports the name from elsewhere, as kombu's ``from cached_property import ...``)."""
        r = self.result
        for attr, start in zip(("classes", "functions", "variables", "typevar_decls"), before[:4], strict=True):
            items = getattr(r, attr)
            setattr(r, attr, items[:start] + [i for i in items[start:] if i.name not in names])
        start = before[4]
        r.imports = r.imports[:start] + [i for i in r.imports[start:] if i.local.split(".")[0] not in names]

    visit_TryStar = visit_Try

    def visit_With(self, node: ast.With) -> None:
        """Visit the body of a top-level ``with``.

        Parameters
        ----------
        node : ast.With
            The ``with`` statement.
        """
        for child in node.body:
            self.visit(child)

    def generic_visit(self, node: ast.AST) -> None:  # type: ignore[override]
        """Ignore nodes the visitor has no handler for, so nothing nested is harvested.

        Parameters
        ----------
        node : ast.AST
            The unhandled node.
        """


def ast_harvest(source: str, tree: ast.Module | None = None, version_branches: bool = False) -> ASTSymbols:
    """Parse *source* and return its structural metadata without executing it.

    Parameters
    ----------
    source : str
        Python source text.
    tree : ast.Module, optional
        The already parsed *source*, to avoid parsing it twice. Defaults to None.
    version_branches : bool, optional
        Harvest every branch of ``sys.version_info`` / ``sys.platform``
        tests, tagging definitions with their ``branch``; by default only
        the branch this interpreter takes. Defaults to False.

    Returns
    -------
    ASTSymbols
        Harvested classes, functions, variables, type declarations and
        ``__all__``.  Empty but valid on :exc:`SyntaxError`.

    See Also
    --------
    ASTHarvester : The visitor behind this function.

    Examples
    --------
    >>> syms = ast_harvest("class Foo(Bar): pass")
    >>> syms.classes[0].name, syms.classes[0].bases
    ('Foo', ['Bar'])
    >>> ast_harvest("X = TypeVar('X')").typevar_decls[0].kind
    'TypeVar'
    """
    return ASTHarvester(source, tree, version_branches).harvest()


def _unpacked(target: ast.expr, value: ast.expr | None) -> list[tuple[str, ast.expr | None]]:
    """``(name, value)`` for each name *target* binds; ``A, (B, C) = 1, (2, 3)`` pairs every name with its part.

    When the shapes do not match (``A, B = pair()``, a starred target) the names get no value: the runtime
    value types them in import mode.
    """
    if isinstance(target, ast.Name):
        return [(target.id, value)]
    if not isinstance(target, (ast.Tuple, ast.List)):
        return []
    parts = value.elts if isinstance(value, (ast.Tuple, ast.List)) else None
    starred = any(isinstance(e, ast.Starred) for e in target.elts)
    if parts is None or starred or len(parts) != len(target.elts):
        names = [e.value if isinstance(e, ast.Starred) else e for e in target.elts]
        return [pair for e in names for pair in _unpacked(e, None)]
    return [pair for e, part in zip(target.elts, parts, strict=True) for pair in _unpacked(e, part)]


def _call_places(target: ast.expr, value: ast.expr | None) -> dict[str, FromCall]:
    """Each name of ``x = callee(...)`` or a flat ``a, *b = callee(...)`` with its place, for the callee's return
    type to type; ``callee(...)[i]`` and ``callee(...)[a:b:c]`` with int literals take that item first."""
    item = None
    if isinstance(value, ast.Subscript) and isinstance(value.value, ast.Call):
        item = _literal_item(value.slice)
        value = value.value if item is not None else None
    if not isinstance(value, ast.Call):
        return {}
    if isinstance(target, ast.Name):
        return {target.id: FromCall(unparse(value.func) or "", item=item)}
    if not isinstance(target, (ast.Tuple, ast.List)):
        return {}
    names = [e.value if isinstance(e, ast.Starred) else e for e in target.elts]
    if not all(isinstance(n, ast.Name) for n in names):
        return {}
    callee = unparse(value.func) or ""
    star = next((i for i, e in enumerate(target.elts) if isinstance(e, ast.Starred)), None)
    return {n.id: FromCall(callee, i, len(names), star, item) for i, n in enumerate(names) if isinstance(n, ast.Name)}


def _literal_item(node: ast.expr) -> int | tuple[int | None, int | None, int | None] | None:
    """The int index, or ``(start, stop, step)`` of a slice of int literals, *node* writes; ``None`` otherwise."""
    def number(part: ast.expr) -> int | None:
        sign = -1 if isinstance(part, ast.UnaryOp) and isinstance(part.op, ast.USub) else 1
        inner = part.operand if isinstance(part, ast.UnaryOp) and sign == -1 else part
        return sign * inner.value if isinstance(inner, ast.Constant) and type(inner.value) is int else None

    if not isinstance(node, ast.Slice):
        return number(node)
    parts = (node.lower, node.upper, node.step)
    start, stop, step = (None if p is None else number(p) for p in parts)
    found = (start, stop, step)
    return None if any(p is not None and f is None for p, f in zip(parts, found, strict=True)) else found



_TYPE_IGNORE = re.compile(r"#\s*type:\s*ignore(?:\[[^\]]*\])?")


def _note_type_ignores(lines: list[str], functions: list[FunctionInfo], classes: list[ClassInfo],
                       variables: list[VariableInfo]) -> None:
    """Record the ``# type: ignore[...]`` comment on each ``def`` line, first decorator line and annotated
    assignment, in nested classes too (the AST drops comments)."""
    for info in [*functions, *(v for v in variables if v.annotation_str is not None)]:
        line = lines[info.lineno - 1] if 0 < info.lineno <= len(lines) else ""
        found = _TYPE_IGNORE.search(line)
        if found:
            info.type_ignore = found.group(0)
        top = info.lineno - 1
        while top > 0 and lines[top - 1].lstrip().startswith("@"):
            top -= 1
        found = _TYPE_IGNORE.search(lines[top]) if isinstance(info, FunctionInfo) and top < info.lineno - 1 else None
        if found:
            info.decorator_type_ignore = found.group(0)
    for cls in classes:
        _note_type_ignores(lines, cls.methods, cls.classes, cls.attributes)


def _note_import_ignores(lines: list[str], imports: list[ImportInfo]) -> None:
    """Record the ``# type: ignore[...]`` comment on each import statement's first line, where type checkers
    honour it for every name of the statement (trio's ``from socket import (  # type: ignore[attr-defined]``)."""
    for imp in imports:
        found = _TYPE_IGNORE.search(lines[imp.lineno - 1]) if 0 < imp.lineno <= len(lines) else None
        if found:
            imp.type_ignore = found.group(0)


_CONSTRUCTORS = frozenset({"bool", "int", "float", "complex", "str", "bytes", "bytearray", "frozenset",
                           "list", "dict", "set", "tuple"})


def _builtins_rebound(tree: ast.Module) -> frozenset[str]:
    """The builtin type names *tree* binds at module level (``from numpy import bool``, ``def str(...)``)."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            found.update((a.asname or a.name).partition(".")[0] for a in node.names)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            found.add(node.id)
    return frozenset(found & _CONSTRUCTORS)


def _constructed(value: ast.expr, shadowed: frozenset[str]) -> str | None:
    """The builtin type a call such as ``bool(flag)`` or ``int(text)`` makes, unless the module rebinds its name.

    Examples
    --------
    >>> _constructed(ast.parse("bool(X)", mode="eval").body, frozenset())
    'bool'
    >>> _constructed(ast.parse("bool(X)", mode="eval").body, frozenset({"bool"})) is None
    True
    """
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in _CONSTRUCTORS \
            and value.func.id not in shadowed:
        return value.func.id
    return None


def _module_bound_names(tree: ast.Module) -> set[str]:
    """The names *tree* binds in its module namespace, wherever the binding statement is (see ``bound_names``)."""
    names: set[str] = set()
    scopes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    queue: list[ast.AST] = list(tree.body)
    while queue:
        node = queue.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        if isinstance(node, scopes):
            names.update(n for sub in ast.walk(node) if isinstance(sub, ast.Global) for n in sub.names)
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in node.names)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        queue.extend(ast.iter_child_nodes(node))
    return names
