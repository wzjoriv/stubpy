"""
The private class members a module reads as attributes, with what their receivers are, read from its tree.
"""
from __future__ import annotations

import ast
import bisect
from dataclasses import dataclass


@dataclass(frozen=True)
class MemberUse:
    """One ``receiver._name`` access.

    *kind* says how *receiver* names the class the lookup starts from: ``"self"`` and ``"super"`` give the dotted
    name of the enclosing class (its ``self``/``cls`` parameter, or ``super()``), ``"name"`` a module-level dotted
    name (a class, or an instance bound to one), ``"type"`` the annotation or constructor of a local name, and
    ``"self_attr"`` the enclosing class and one of its attributes (``self.store._x``) joined by ``:``.
    """
    kind: str
    receiver: str
    name: str


def private_member(name: str) -> bool:
    """True for a single-underscore member name a stub hides: not a dunder, not name-mangled.

    Examples
    --------
    >>> private_member("_x"), private_member("__x"), private_member("__x__"), private_member("x")
    (True, False, False, False)
    """
    return name.startswith("_") and not name.startswith("__")


def member_uses(tree: ast.Module, source: str | None = None) -> tuple[MemberUse, ...]:
    """Return the private member accesses of *tree* whose receiver can be named statically.

    With the *source* of *tree*, the definitions with no ``._`` on any of their lines are not walked.

    Examples
    --------
    >>> code = "class A(B):\\n    def f(self, r: Reg):\\n        self._a(); r._b; super()._c; x._d"
    >>> [(u.kind, u.receiver, u.name) for u in member_uses(ast.parse(code))]
    [('self', 'A', '_a'), ('type', 'Reg', '_b'), ('super', 'A', '_c'), ('name', 'x', '_d')]
    """
    found: list[MemberUse] = []
    lines = None if source is None else [i for i, line in enumerate(source.splitlines(), 1) if "._" in line]
    _scope(tree.body, [], "", None, found, lines)
    return tuple(dict.fromkeys(found))


_Env = dict[str, "tuple[str, str] | None"]
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def _scope(nodes: list, envs: list[_Env], qual: str | None, env: _Env | None, found: list[MemberUse],
           lines: list[int] | None = None) -> None:
    """Collect the reads of one scope's *nodes*, then of the scopes nested in it.

    *qual* is the dotted name of the class whose body *nodes* are (``""`` at module level, ``None`` when it cannot
    be named); *env* the function scope being read, whose bindings are recorded, or ``None`` for a class or module.
    Definitions of a class or module body that no line of *lines* falls in are skipped.
    """
    if env is None and lines is not None:
        nodes = [n for n in nodes if not isinstance(n, _SCOPES[:3]) or _touches(n, lines)]
    reads: list[ast.Attribute] = []
    nested: list[ast.AST] = []
    binds: dict[str, set[str | None]] = {}
    shared: set[str] = set()
    pending = list(nodes)
    while pending:
        node = pending.pop()
        if isinstance(node, _SCOPES):
            nested.append(node)
            if isinstance(node, ast.Lambda):
                pending.extend((*node.args.defaults, *(d for d in node.args.kw_defaults if d is not None)))
                continue
            pending.extend(node.decorator_list)
            if isinstance(node, ast.ClassDef):
                pending.extend((*node.bases, *node.keywords))
            else:
                pending.extend((*node.args.defaults, *(d for d in node.args.kw_defaults if d is not None)))
            binds.setdefault(node.name, set()).add(None)
            continue
        if isinstance(node, ast.Attribute):
            if private_member(node.attr):
                reads.append(node)
        elif env is not None:
            if not _bind(node, binds, shared, pending):
                continue
        pending.extend(ast.iter_child_nodes(node))
    if env is not None:
        for name, types in binds.items():
            if name not in shared:
                (text,) = types if len(types) == 1 else (None,)
                env.setdefault(name, ("type", text) if text else None)
    chain = [*envs, env] if env is not None else envs
    found.extend(use for use in (_receiver(n.value, n.attr, chain) for n in reversed(reads)) if use is not None)
    for node in reversed(nested):
        if isinstance(node, ast.ClassDef):
            inner = None if env is not None or qual is None else (f"{qual}.{node.name}" if qual else node.name)
            _class(node, chain, inner, found, lines)
        elif isinstance(node, ast.Lambda):
            _scope([node.body], chain, None, {a.arg: None for a in ast.walk(node.args) if isinstance(a, ast.arg)},
                   found)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _function(node, chain, None, found)


def _class(node: ast.ClassDef, envs: list[_Env], qual: str | None, found: list[MemberUse],
           lines: list[int] | None) -> None:
    """Read a class body: its methods take *qual* as the class of their ``self`` / ``cls`` parameter."""
    methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    _scope([n for n in node.body if n not in methods], envs, qual, None, found, lines)
    for method in methods if lines is None else [m for m in methods if _touches(m, lines)]:
        pending = [*method.decorator_list, *method.args.defaults, *(d for d in method.args.kw_defaults if d)]
        _scope(pending, envs, qual, None, found)
        _function(method, envs, qual, found)


def _touches(node: ast.stmt, lines: list[int]) -> bool:
    """True when a line of the sorted *lines* falls within *node*, decorators included."""
    start = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", ()))])
    at = bisect.bisect_left(lines, start)
    return at < len(lines) and lines[at] <= (node.end_lineno or node.lineno)


def _function(node: ast.FunctionDef | ast.AsyncFunctionDef, envs: list[_Env], owner: str | None,
              found: list[MemberUse]) -> None:
    env: _Env = {}
    params = [*node.args.posonlyargs, *node.args.args]
    static = any(isinstance(d, ast.Name) and d.id == "staticmethod" for d in node.decorator_list)
    for i, arg in enumerate([*params, *node.args.kwonlyargs]):
        text = annotated_class(arg.annotation)
        env[arg.arg] = ("type", text) if text else None
        if i == 0 and owner is not None and not static and arg in params:
            env[arg.arg] = ("self", owner)
    for star in (node.args.vararg, node.args.kwarg):
        if star is not None:
            env[star.arg] = None
    if owner is not None:
        env["__class__"] = ("self", owner)
    _scope(node.body, envs, None, env, found)


def _bind(node: ast.AST, binds: dict[str, set[str | None]], shared: set[str], pending: list) -> bool:
    """Record the names *node* binds in a function: to a type when the binding states one. ``False`` when its
    children are already queued on *pending*."""
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        binds.setdefault(node.target.id, set()).add(annotated_class(node.annotation))
        pending.extend(n for n in (node.value,) if n is not None)
        return False
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        made = _dotted(node.value.func) if isinstance(node.value, ast.Call) else None
        binds.setdefault(node.targets[0].id, set()).add(made)
        pending.append(node.value)
        return False
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        binds.setdefault(node.id, set()).add(None)
    elif isinstance(node, ast.ExceptHandler) and node.name:
        binds.setdefault(node.name, set()).add(None)
    elif isinstance(node, (ast.Import, ast.ImportFrom)):
        for alias in node.names:
            binds.setdefault((alias.asname or alias.name).partition(".")[0], set()).add(None)
    elif isinstance(node, (ast.Global, ast.Nonlocal)):
        shared.update(node.names)
    return True


def _receiver(node: ast.expr, attr: str, envs: list[_Env]) -> MemberUse | None:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super":
        bound = _bound("__class__", envs)
        return MemberUse("super", bound[1], attr) if isinstance(bound, tuple) else None
    dotted = _dotted(node)
    if dotted is None:
        return None
    head, _, rest = dotted.partition(".")
    bound = _bound(head, envs)
    if bound is False:
        return MemberUse("name", dotted, attr)
    if not isinstance(bound, tuple):
        return None
    kind, text = bound
    if not rest:
        return MemberUse(kind, text, attr)
    if kind == "self" and "." not in rest:
        return MemberUse("self_attr", f"{text}:{rest}", attr)
    return None


def _bound(name: str, envs: list[_Env]) -> tuple[str, str] | None | bool:
    """What the innermost function scope binding *name* says of it; ``False`` when none binds it."""
    for env in reversed(envs):
        if name in env:
            return env[name]
    return False


def _dotted(node: ast.expr) -> str | None:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    return ".".join([node.id, *reversed(parts)])


def annotated_class(node: ast.expr | None) -> str | None:
    """The dotted class an annotation names, through quotes, ``X | None``, ``Optional[X]`` and ``X[...]``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            node = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        sides = [s for s in (node.left, node.right) if not (isinstance(s, ast.Constant) and s.value is None)]
        return annotated_class(sides[0]) if len(sides) == 1 else None
    if isinstance(node, ast.Subscript):
        head = _dotted(node.value)
        if head is not None and head.rpartition(".")[2] == "Optional":
            return annotated_class(node.slice)
        return head
    return _dotted(node) if node is not None else None
