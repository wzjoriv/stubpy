"""
Harvested module-level facts: import statements, variables and type variables.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

from ._part_models import Branch
from ._part_models import ConsumedHints as ConsumedHints
from ._part_models import NonLiteralDefault as NonLiteralDefault
from ._part_models import VersionBlock as VersionBlock
from ._part_models import on_taken_path as on_taken_path


@dataclass
class ImportInfo:
    """One imported name: ``from <module> import <name> as <asname>`` or ``import <name>``.

    Attributes
    ----------
    module : str or None
        Source module with its leading dots; ``None`` for a plain ``import``.
    name : str
        The imported name or module.
    asname : str or None
        The ``as`` alias, if any.
    lineno : int
        Source line.
    branch : tuple
        The version branches enclosing the import; ``()`` when unconditional.
    type_ignore : str or None
        The ``# type: ignore[...]`` comment on the statement's first line, kept on the stub's import.

    Examples
    --------
    >>> ImportInfo(".sibling", "Thing", "T").local
    'T'
    """
    module: str | None
    name: str
    asname: str | None = None
    lineno: int = 0
    branch: Branch = ()
    type_ignore: str | None = None

    @property
    def local(self) -> str:
        """The name the import binds in the module.

        Returns
        -------
        str
            The alias, the imported name, or the first component of a dotted plain import.

        Examples
        --------
        >>> ImportInfo(None, "os.path").local
        'os'
        >>> ImportInfo("pkg", "Thing").local
        'Thing'
        """
        if self.asname:
            return self.asname
        return self.name if self.module is not None else self.name.split(".")[0]


@dataclass
class VariableInfo:
    """Metadata for one module-level assignment, annotated or not.

    Attributes
    ----------
    name, lineno : str, int
        Variable name and source line.
    annotation_str : str or None
        Unparsed annotation.
    value_repr : str or None
        Unparsed assigned value.
    inferred_type_str : str or None
        Type inferred from a literal value.
    branch : tuple
        The version branches enclosing the assignment; ``()`` when unconditional.
    call : FromCall or None
        The call whose result the name takes: ``x = f(...)``, ``a, *b = f(...)`` or a decorator.
    type_ignore : str or None
        The ``# type: ignore[...]`` comment on the statement's first line, kept on the stub's line.

    Examples
    --------
    >>> VariableInfo(name="MAX", lineno=1, annotation_str="int", value_repr="10").annotation_str
    'int'
    """
    name: str
    lineno: int
    annotation_str: str | None = None
    value_repr: str | None = None
    inferred_type_str: str | None = None
    branch: Branch = ()
    call: FromCall | None = None
    type_ignore: str | None = None

    @property
    def declares_only(self) -> bool:
        """True for a bare annotation, ``name: T`` with no value (``if TYPE_CHECKING: filter: _Settable``).

        Examples
        --------
        >>> VariableInfo("x", 1, "int").declares_only, VariableInfo("x", 1, "int", "0").declares_only
        (True, False)
        """
        return self.annotation_str is not None and self.value_repr is None


@dataclass(frozen=True)
class FromCall:
    """The callee whose result a name takes, and its place among the targets of ``a, *b, c = callee(...)``.

    *index* is ``None`` when the name takes the whole result (``x = callee(...)``, ``@callee``). *item* is the
    literal index or ``(start, stop, step)`` slice of ``callee(...)[...]``; *applied* marks ``@callee(...)``, whose
    result is applied to the function.

    Examples
    --------
    >>> FromCall("pair", 1, 2).index
    1
    """
    callee: str
    index: int | None = None
    count: int = 1
    star: int | None = None
    item: int | tuple[int | None, int | None, int | None] | None = None
    applied: bool = False

    @classmethod
    def of_decorator(cls, outer: str) -> FromCall | None:
        """The callee of an outermost ``@name`` / ``@a.b`` or ``@factory(...)`` decorator, or ``None``.

        Examples
        --------
        >>> FromCall.of_decorator("cli.group(name='x')")
        FromCall(callee='cli.group', index=None, count=1, star=None, item=None, applied=True)
        """
        try:
            node = ast.parse(outer, mode="eval").body
        except SyntaxError:
            return None
        applied = isinstance(node, ast.Call)
        callee = ast.unparse(node.func if isinstance(node, ast.Call) else node)
        return cls(callee, applied=applied) if all(p.isidentifier() for p in callee.split(".")) else None


@dataclass
class TypeVarInfo:
    """A ``TypeVar``, ``ParamSpec``, ``TypeVarTuple``, ``TypeAlias`` or ``NewType`` declaration.

    Attributes
    ----------
    name, lineno : str, int
        Declared name and source line.
    kind : str
        The construct, e.g. ``"TypeVar"`` or ``"TypeAlias"``.
    source_str : str
        The unparsed right-hand side.
    type_params : list of str
        PEP 695 parameters of ``type Name[T] = ...``.
    branch : tuple
        The version branches enclosing the declaration; ``()`` when unconditional.

    Examples
    --------
    >>> TypeVarInfo(name="T", lineno=3, kind="TypeVar", source_str="TypeVar('T')").kind
    'TypeVar'
    """
    name: str
    lineno: int
    kind: str
    source_str: str
    type_params: list[str] = field(default_factory=list)
    branch: Branch = ()
