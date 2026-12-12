"""
Run options: :class:`Config` and its :class:`Merge`, :class:`UnionStyle`, :class:`AliasStyle` and :class:`VersionBranches` enums.
"""
from __future__ import annotations

import dataclasses
import difflib
import functools
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from stubpy._constants import DEFAULT_EXCLUDE, DEFAULT_IMPORT_TIMEOUT
from stubpy._deprecated import both, warn
from stubpy.config._constants import DEFAULT_TARGET_PYTHON

from ._choices import AliasStyle, Merge, UnionStyle, VersionBranches, _Choice
from ._docstrings import DocstringTargets
from ._imports import ImportPolicy, coerce_imports, coerce_patterns

_BOOL_FIELDS = (
    "include_private", "respect_all", "include_docstrings", "infer_types",
    "resolve_kwargs", "resolve_args", "verbose", "strict", "array_metadata", "cache", "stub_package", "typecheck", "prune",
    "isolate_imports",
)
_LIST_FIELDS = ("exclude", "extend_exclude", "targets", "modules")
_CHOICE_FIELDS: dict[str, type[_Choice]] = {
    "merge": Merge, "union_style": UnionStyle, "alias_style": AliasStyle, "version_branches": VersionBranches,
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
    imports : str or sequence of str
        Which modules stubpy may import (execute): ``"all"`` (the default),
        ``"none"`` (source analysis only, nothing is executed), ``"stdlib"``,
        or a list of dotted names (``pkg`` or ``pkg.*``, each with its
        submodules) allowed on top of the standard library.  A target whose
        import is blocked, directly or through one of its imports, is stubbed
        from its source with an INFO.  This limits import-time side effects;
        it is not a security sandbox.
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
        Deprecated spelling: ``isolate`` (removed in 1.23.0).
    include_private : bool
        Stub names that start with ``_``.  Defaults to ``False``.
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
    merge : Merge or str
        Merge the generated stub into an existing ``.pyi``, keeping what
        the user wrote: edits outside ``# stubpy: generated begin/end``
        regions and ``# stubpy: manual begin/end`` blocks.  ``"auto"``
        merges only into a stub that has such markers and otherwise
        overwrites as usual; ``"always"`` merges into every stub (a new stub
        is wrapped in generated markers, one without markers is left alone);
        ``"never"`` overwrites.  Defaults to ``"auto"``.  Deprecated
        spelling: ``incremental`` (removed in 1.23.0), where ``True`` is
        ``"always"``, ``False`` is ``"never"`` and ``"auto"`` is ``"auto"``.
    resolve_kwargs : bool
        Expand ``**kwargs`` into the parameters it is forwarded to.
        Defaults to ``True``.
    resolve_args : bool
        Expand ``*args`` into the positional parameters it is forwarded to.
        Defaults to ``True``.
    union_style : UnionStyle or str
        ``"modern"`` (``X | None``) or ``"legacy"`` (``Optional[X]``).
        Defaults to ``"modern"``.
    alias_style : AliasStyle or str
        ``"legacy"`` (``X: TypeAlias = ...``), ``"pep695"``
        (``type X = ...``) or ``"auto"``.  Defaults to ``"legacy"``.
        ``"compatible"`` is the deprecated spelling of ``"legacy"`` (removed
        in 1.23.0).
    version_branches : VersionBranches or str
        ``"emit"`` copies ``if sys.version_info ...`` / ``if sys.platform ...``
        blocks into the stub with every branch; ``"resolve"`` keeps only the
        branch the running interpreter takes.  Defaults to ``"emit"``.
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
        If a flag is not a ``bool`` or a list field is not a list of strings,
        or a deprecated option is given together with its replacement.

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
    imports: str | tuple[str, ...] = "all"
    deny_imports: tuple[str, ...] = ()
    import_timeout: float = DEFAULT_IMPORT_TIMEOUT
    isolate_imports: bool = False
    include_private: bool = False
    respect_all: bool = True
    include_docstrings: bool = False
    infer_types: bool = False
    merge: Merge = Merge.AUTO
    resolve_kwargs: bool = True
    resolve_args: bool = True
    union_style: UnionStyle = UnionStyle.MODERN
    alias_style: AliasStyle = AliasStyle.LEGACY
    version_branches: VersionBranches = VersionBranches.EMIT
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
        object.__setattr__(self, "deny_imports", coerce_patterns(self.deny_imports, "deny_imports"))
        object.__setattr__(self, "import_timeout", _timeout(self.import_timeout))
        object.__setattr__(self, "line_length", _line_length(self.line_length))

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
            On an unknown key (with the closest valid name) or an invalid value;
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
        data = _current_keys(data, problems)
        for key, value in data.items():
            name = str(key).replace("-", "_")
            if name not in names:
                close = difflib.get_close_matches(name, names, n=1)
                hint = f"; did you mean {close[0]!r}?" if close else ""
                problems.append(ValueError(f"Unknown stubpy option {key!r}{hint}"))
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
    def isolate(self) -> bool:
        """Deprecated spelling of ``isolate_imports``; removed in 1.23.0."""
        warn("Config.isolate", "Config.isolate_imports")
        return self.isolate_imports

    @property
    def incremental(self) -> bool | Literal["auto"]:
        """Deprecated spelling of ``merge`` (``"always"`` is ``True``, ``"never"`` is ``False``); removed in 1.23.0."""
        warn("Config.incremental", "Config.merge")
        return {Merge.ALWAYS: True, Merge.NEVER: False}.get(self.merge, "auto")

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
        """The :class:`ImportPolicy` of ``imports`` and ``deny_imports``."""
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
        return dataclasses.replace(self, **_current_names(changes, stacklevel=4))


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


def _merge_of(value: Any) -> str:
    """The ``merge`` value of an ``incremental`` one: ``True`` is ``"always"``, ``False`` ``"never"``."""
    if isinstance(value, bool):
        return "always" if value else "never"
    if isinstance(value, str) and value.strip().lower() == "auto":
        return "auto"
    raise TypeError(f'incremental must be a bool or "auto", not {value!r}')


_RENAMED_OPTIONS: dict[str, tuple[str, Any, str]] = {
    "isolate": ("isolate_imports", lambda value: value, ""),
    "incremental": ("merge", _merge_of, ' (true is "always", false is "never")'),
}


def _current_names(changes: Mapping[str, Any], stacklevel: int) -> dict[str, Any]:
    """*changes* with the deprecated option names replaced by their current ones, each with a warning."""
    out = dict(changes)
    for old, (new, convert, note) in _RENAMED_OPTIONS.items():
        if old in out:
            if new in out:
                raise TypeError(both(repr(old), repr(new)))
            warn(repr(old), repr(new), note, stacklevel=stacklevel)
            out[new] = convert(out.pop(old))
    return out


def _current_keys(data: Mapping[str, Any], problems: list[Exception]) -> dict[Any, Any]:
    """*data* with deprecated keys (dashes read as underscores) replaced by their current names, warning once each."""
    out = dict(data)
    for key in list(out):
        name = str(key).replace("-", "_")
        if name not in _RENAMED_OPTIONS:
            continue
        new, convert, note = _RENAMED_OPTIONS[name]
        value = out.pop(key)
        if any(str(k).replace("-", "_") == new for k in out):
            problems.append(ValueError(both(repr(name), repr(new))))
            continue
        warn(repr(name), repr(new), note, stacklevel=4)
        try:
            out[new] = convert(value)
        except TypeError as exc:
            problems.append(exc)
    return out


def _accept_deprecated_names(init: Any) -> Any:
    @functools.wraps(init)
    def __init__(self: Config, *args: Any, **kwargs: Any) -> None:
        init(self, *args, **_current_names(kwargs, stacklevel=4))

    return __init__


Config.__init__ = _accept_deprecated_names(Config.__init__)  # type: ignore[method-assign]
