"""
Run options: :class:`Config` and its :class:`Merge`, :class:`UnionStyle`, :class:`AliasStyle`,
:class:`VersionBranches`, :class:`OverriddenFinal` and :class:`DefaultInference` enums.
"""
from __future__ import annotations

import dataclasses
import functools
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from stubpy._constants import DEFAULT_EXCLUDE, DEFAULT_IMPORT_TIMEOUT
from stubpy.config._constants import DEFAULT_TARGET_PYTHON

from ._choices import (
    AliasStyle,
    DefaultInference,
    Merge,
    OverriddenFinal,
    UnionStyle,
    VersionBranches,
    _Choice,
)
from ._docstrings import DocstringTargets
from ._imports import ImportPolicy, coerce_imports, coerce_patterns
from ._renamed import unknown_option_message

_BOOL_FIELDS = (
    "include_private", "keep_used_private", "respect_all", "include_docstrings", "infer_types",
    "forward_kwargs", "forward_args", "types_from_base", "forward_docs", "verbose", "strict", "array_metadata", "cache", "stub_package", "typecheck", "prune",
    "isolate_imports",
)
_LIST_FIELDS = ("exclude", "extend_exclude", "targets", "modules")
_CHOICE_FIELDS: dict[str, type[_Choice]] = {
    "merge": Merge, "union_style": UnionStyle, "alias_style": AliasStyle, "version_branches": VersionBranches,
    "overridden_final": OverriddenFinal,
    "default_inference": DefaultInference,
}


@dataclass(frozen=True)
class Config:
    """Options for one stubpy run.

    Every field has a default, so ``Config()`` is a valid configuration.
    Instances are immutable; use :meth:`replace` to derive a changed copy.
    Enum fields also accept their string values (``union_style="legacy"``).
    Pass one to :func:`~stubpy.render`, :func:`~stubpy.generate` or
    :func:`~stubpy.check`, or read it from a file with :func:`load_config`.

    Parameters
    ----------
    imports : str
        Which modules stubpy may import (execute): ``"all"`` (the default),
        ``"none"`` (source analysis only, nothing is executed) or
        ``"stdlib"``.  A target whose import is blocked, directly or through
        one of its imports, is stubbed from its source with an INFO.  This
        limits import-time side effects; it is not a security sandbox.
    allow_imports : sequence of str
        Dotted names (``pkg`` or ``pkg.*``, each with its submodules) allowed
        on top of the standard library: when set, ``"all"`` becomes the
        standard library plus these.  ``imports = "none"`` still imports
        nothing.  Defaults to none.
    deny_imports : sequence of str
        Dotted names (``pkg`` or ``pkg.*``) never imported, whatever
        *imports* allows.  Defaults to none.
    import_timeout : float
        Seconds one module may take to import.  A longer import (a module
        waiting for input, the network or a lock, or looping forever) stops
        the run with exit code 2 and the stack of every thread.  ``0``
        disables the limit.  Defaults to ``300.0``.
    isolate_imports : bool
        Import each module in a child process first; a module whose child
        does not finish within *import_timeout* is stubbed from its source
        with a WARNING and the run goes on.  Each module is imported twice,
        so runs are slower.  No effect on Pyodide.  Defaults to ``False``.
    include_private : bool
        Stub names that start with ``_``.  Defaults to ``False``.
    keep_used_private : bool
        Keep a private class member (``_name``) that another module of the
        package reads (``self._name`` in a subclass, ``REGISTRY._name`` on an
        instance), so the package's own code type-checks against its stubs.
        No effect with *include_private*.  Defaults to ``True``.
    respect_all : bool
        When a module defines ``__all__``, stub only the public names it
        lists.  Defaults to ``True``.
    include_docstrings : bool
        Use each symbol's docstring as its stub body instead of ``...``.
        Defaults to ``False``.
    infer_types : bool
        Fill in missing parameter and return types from NumPy, Google or
        Sphinx docstrings.  Defaults to ``False``.  Safe return types and the
        docstring types of forwarded keywords are inferred either way.
    default_inference : DefaultInference or str
        Where an unannotated parameter takes the type of its default
        (``x=0`` gives ``x: int = 0``): ``"source"`` for Python functions
        only, ``"all"`` for compiled callables too, whose text signatures
        often carry placeholder defaults.  Defaults to ``"source"``.
    merge : Merge or str
        Merge the generated stub into an existing ``.pyi``, keeping what
        the user wrote: edits outside ``# stubpy: generated begin/end``
        regions and ``# stubpy: manual begin/end`` blocks.  ``"auto"``
        merges only into a stub that has such markers and otherwise
        overwrites as usual; ``"always"`` merges into every stub (a new stub
        is wrapped in generated markers, one without markers is left alone);
        ``"never"`` overwrites.  Defaults to ``"auto"``.
    forward_kwargs : bool
        Expand ``**kwargs`` into the parameters it is forwarded to.
        Defaults to ``True``.
    forward_args : bool
        Expand ``*args`` into the positional parameters it is forwarded to.
        Defaults to ``True``.
    types_from_base : bool
        Give an untyped parameter or return of a method override the type of
        the first base method up the MRO that has one.  Defaults to ``True``.
    forward_docs : bool
        Add the descriptions of expanded ``*args`` / ``**kwargs`` parameters,
        taken from the docstring they are documented in, to the stub
        function's docstring, in that docstring's style.  Defaults to ``True``.
    forward_docs_limit : int
        The most entries ``forward_docs`` adds to one docstring; above it a
        See Also reference to the source is added instead.  Defaults to ``15``.
    union_style : UnionStyle or str
        ``"modern"`` (``X | None``) or ``"legacy"`` (``Optional[X]``).
        Defaults to ``"modern"``.
    alias_style : AliasStyle or str
        ``"legacy"`` (``X: TypeAlias = ...``), ``"pep695"``
        (``type X = ...``) or ``"auto"``.  Defaults to ``"legacy"``.
    version_branches : VersionBranches or str
        ``"emit"`` copies ``if sys.version_info ...`` / ``if sys.platform ...``
        blocks into the stub with every branch; ``"resolve"`` keeps only the
        branch the running interpreter takes.  Defaults to ``"emit"``.
    overridden_final : OverriddenFinal or str
        ``"drop"`` declares a ``Final`` class attribute a subclass overrides, or
        that overrides a writable base attribute, with its plain type and warns;
        ``"keep"`` keeps the ``Final``.  Defaults to ``"drop"``.
    exclude : sequence of str
        Patterns of files and folders a folder run skips; setting it
        replaces the defaults (hidden names ``.*``, ``__pycache__``,
        ``build``, ``dist``, ``.venv``, ``venv``, ``*.egg-info``, ``.git``,
        ``.tox``, ``.nox`` and ``<non-identifier>``, any folder or module
        name Python cannot import).  A pattern with ``/`` matches the path
        relative to the folder target, one without matches any single name.
        Files named directly are never skipped.
    extend_exclude : sequence of str
        More patterns, added to *exclude*.
    output_dir : str or None
        Stub root used when :func:`~stubpy.generate` gets no ``output_dir``;
        ``None`` writes each stub next to its source.
    prune : bool
        After a run over a folder, remove (``generate``) or report as stale
        (``check``) the ``.pyi`` files under its stub tree that no module
        produced, such as stubs left behind by a moved or deleted module.
        Stubs tracked by git are never touched.  Defaults to ``False``.
    typecheck : bool
        Type-check the written stubs with mypy (or pyright, when mypy is not
        installed) and report each error as a WARNING on its stub.  Defaults
        to ``False``.
    cache : bool
        Reuse the stub of a module whose source, and the sources of the
        package modules it imports, are unchanged since the last run with
        the same options, stubpy and Python.  Defaults to ``False``.
    cache_dir : str
        Folder of the run cache.  Defaults to ``".stubpy_cache"`` (relative
        to the working folder).
    stub_package : bool
        Write each top-level package as a PEP 561 stub-only distribution
        ``<output>/<pkg>-stubs/`` (a ``pyproject.toml`` and the
        ``<pkg>-stubs`` package with a partial ``py.typed``).  Needs an
        output folder.  Defaults to ``False``.
    targets : sequence of str
        Paths, folders or globs to act on when no target is given.
    modules : sequence of str
        Dotted module names to act on when no target is given.
    verbose : bool
        Report INFO diagnostics on the command line.  Defaults to ``False``.
    strict : bool
        Count WARNING diagnostics as failures.  Defaults to ``False``.
    docstrings : DocstringTargets or mapping
        The ``[tool.stubpy.docstrings]`` table: the hand-written stubs
        ``stubpy docstrings`` syncs when given no STUB.
    array_metadata : bool
        Keep the shape, order and device of nanobind arrays:
        ``ndarray[dtype=float32, shape=(*, 3), order='C']`` becomes
        ``Annotated[NDArray[float32], dict(shape=(None, 3), order='C')]``, as
        nanobind's own stub generator writes it.  Defaults to ``False``
        (a plain ``NDArray``).
    line_length : int
        Columns a ``def`` may use on one line; a longer signature gets one parameter per line. ``0`` keeps
        that layout for every signature with more than two parameters. Without a stubpy setting,
        ``[tool.ruff] line-length`` from the same ``pyproject.toml`` is used. Defaults to 88.
    target_python : str
        Oldest Python (``"3.10"``) the stubs must import on: ``typing`` names
        added later (``Self``, ``override``, ``TypeIs``, ``deprecated``, ...)
        are imported from ``typing_extensions``.  Defaults to ``"3.10"``.

    Raises
    ------
    ValueError
        If an enum field gets an unknown value.
    TypeError
        If a flag is not a ``bool`` or a list field is not a list of strings.

    See Also
    --------
    load_config : Read a configuration from ``stubpy.toml`` or ``pyproject.toml``.
    Config.from_dict : Build a configuration from a mapping.

    Examples
    --------
    >>> cfg = Config(imports="none", include_private=True)
    >>> cfg.may_import
    False
    >>> cfg.replace(union_style="legacy").union_style.value
    'legacy'
    """
    imports: str = "all"
    allow_imports: tuple[str, ...] = ()
    deny_imports: tuple[str, ...] = ()
    import_timeout: float = DEFAULT_IMPORT_TIMEOUT
    isolate_imports: bool = False
    include_private: bool = False
    keep_used_private: bool = True
    respect_all: bool = True
    include_docstrings: bool = False
    infer_types: bool = False
    default_inference: DefaultInference = DefaultInference.SOURCE
    merge: Merge = Merge.AUTO
    forward_kwargs: bool = True
    forward_args: bool = True
    types_from_base: bool = True
    forward_docs: bool = True
    forward_docs_limit: int = 15
    union_style: UnionStyle = UnionStyle.MODERN
    alias_style: AliasStyle = AliasStyle.LEGACY
    version_branches: VersionBranches = VersionBranches.EMIT
    overridden_final: OverriddenFinal = OverriddenFinal.DROP
    exclude: tuple[str, ...] = DEFAULT_EXCLUDE
    extend_exclude: tuple[str, ...] = field(default_factory=tuple)
    output_dir: str | None = None
    typecheck: bool = False
    prune: bool = False
    cache: bool = False
    cache_dir: str = ".stubpy_cache"
    stub_package: bool = False
    targets: tuple[str, ...] = field(default_factory=tuple)
    modules: tuple[str, ...] = field(default_factory=tuple)
    verbose: bool = False
    strict: bool = False
    array_metadata: bool = False
    target_python: str = DEFAULT_TARGET_PYTHON
    line_length: int = 88
    docstrings: DocstringTargets = DocstringTargets()

    def __post_init__(self) -> None:
        object.__setattr__(self, "target_python", _version_text(self.target_python))
        for name, enum in _CHOICE_FIELDS.items():
            object.__setattr__(self, name, enum.coerce(getattr(self, name), name))
        for name in _BOOL_FIELDS:
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a bool, not {type(getattr(self, name)).__name__}")
        for name in _LIST_FIELDS:
            object.__setattr__(self, name, _string_tuple(getattr(self, name), name))
        if self.output_dir is not None:
            object.__setattr__(self, "output_dir", str(self.output_dir))
        object.__setattr__(self, "docstrings", DocstringTargets.coerce(self.docstrings))
        object.__setattr__(self, "imports", coerce_imports(self.imports))
        object.__setattr__(self, "allow_imports", coerce_patterns(self.allow_imports, "allow_imports"))
        object.__setattr__(self, "deny_imports", coerce_patterns(self.deny_imports, "deny_imports"))
        object.__setattr__(self, "import_timeout", _timeout(self.import_timeout))
        object.__setattr__(self, "line_length", _line_length(self.line_length))
        object.__setattr__(self, "forward_docs_limit", _count(self.forward_docs_limit, "forward_docs_limit"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Config:
        """Build a config from a mapping such as a ``[tool.stubpy]`` table.

        Keys are field names; dashes are read as underscores.

        Parameters
        ----------
        data : mapping
            Option names to values.

        Returns
        -------
        Config
            The options over the defaults.

        Raises
        ------
        ValueError
            On an unknown key (with the name that replaced it, or the closest
            valid name) or an invalid value;
            every problem in *data* is listed in one message.
        TypeError
            If the only problem is a value of the wrong type.

        See Also
        --------
        load_config : Read the mapping from a configuration file.

        Examples
        --------
        >>> Config.from_dict({"include-private": True, "imports": "stdlib"}).imports
        'stdlib'
        """
        names = [f.name for f in dataclasses.fields(cls)]
        kwargs: dict[str, Any] = {}
        problems: list[Exception] = []
        for key, value in data.items():
            name = str(key).replace("-", "_")
            if name not in names:
                problems.append(ValueError(unknown_option_message(str(key), names)))
                continue
            try:
                cls(**{name: value})
            except (TypeError, ValueError) as exc:
                problems.append(exc)
                continue
            kwargs[name] = value
        if len(problems) == 1:
            raise problems[0]
        if problems:
            listed = "".join(f"\n  {exc}" for exc in problems)
            raise ValueError(f"{len(problems)} invalid settings:{listed}")
        return cls(**kwargs)

    @property
    def exclude_patterns(self) -> tuple[str, ...]:
        """``exclude`` followed by ``extend_exclude``, as a tuple of patterns."""
        return (*self.exclude, *self.extend_exclude)

    @property
    def may_import(self) -> bool:
        """False when ``imports`` is ``"none"``: nothing is executed."""
        return self.imports != "none"

    @property
    def import_policy(self) -> ImportPolicy:
        """The :class:`ImportPolicy` of ``imports``, ``allow_imports`` and ``deny_imports``."""
        if self.allow_imports and self.imports != "none":
            return ImportPolicy(self.allow_imports, self.deny_imports)
        return ImportPolicy(self.imports, self.deny_imports)

    @property
    def target_version(self) -> tuple[int, int]:
        """*target_python* as ``(major, minor)``."""
        major, minor = self.target_python.split(".")
        return int(major), int(minor)

    def replace(self, **changes: Any) -> Config:
        """Return a copy with *changes* applied and validated.

        Parameters
        ----------
        **changes
            Field names and their new values, as accepted by :class:`Config`.

        Returns
        -------
        Config
            A new configuration; the original is unchanged.

        Raises
        ------
        TypeError
            If a name is not a field, or a value has the wrong type.
        ValueError
            If an enum field gets an unknown value.

        See Also
        --------
        Config.from_dict : Build a configuration from a mapping.

        Examples
        --------
        >>> Config().replace(include_private=True).include_private
        True
        """
        return dataclasses.replace(self, **changes)


def _checked_init(init: Any) -> Any:
    """Wrap the generated ``__init__``: unknown keywords get the rename or "did you mean" text."""
    names = [f.name for f in dataclasses.fields(Config)]

    @functools.wraps(init)
    def __init__(self: Config, *args: Any, **kwargs: Any) -> None:
        for key in kwargs:
            if key not in names:
                raise TypeError(unknown_option_message(key, names).replace("Unknown stubpy option", "Unexpected Config keyword"))
        init(self, *args, **kwargs)

    return __init__


Config.__init__ = _checked_init(Config.__init__)  # type: ignore[method-assign]


def _timeout(value: Any) -> float:
    """*value* as a float number of seconds, checked to be ``>= 0``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"import_timeout must be a number of seconds, not {type(value).__name__}")
    if not value >= 0:
        raise ValueError(f"import_timeout must be >= 0 (0 disables it), not {value!r}")
    return float(value)


def _version_text(value: Any) -> str:
    """Return a ``"3.X"`` version string, raising ``ValueError`` for anything else."""
    text = str(value).strip()
    if not re.fullmatch(r"3\.\d{1,2}", text):
        raise ValueError(f"target_python must look like '3.10', not {value!r}")
    return text


def _string_tuple(value: Any, name: str) -> tuple[str, ...]:
    """Return *value* as a tuple of strings; a lone string is one item."""
    if isinstance(value, str):
        return (value,)
    if not isinstance(value, Iterable):
        raise TypeError(f"{name} must be a list of strings, not {type(value).__name__}")
    items = tuple(value)
    for item in items:
        if not isinstance(item, (str, bytes)) and not hasattr(item, "__fspath__"):
            raise TypeError(f"{name} must contain strings, not {type(item).__name__}")
    return tuple(str(item) for item in items)


def _line_length(value: object) -> int:
    """*value* as a column count (``0`` turns width-based layout off)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"line_length must be an integer, not {type(value).__name__}")
    if value < 0:
        raise ValueError(f"line_length must be >= 0 (0 turns it off), not {value!r}")
    return value


def _count(value: object, name: str) -> int:
    """*value* as a count of at least ``0``."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, not {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{name} must be >= 0, not {value!r}")
    return value
