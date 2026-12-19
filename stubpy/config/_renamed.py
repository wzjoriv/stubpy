"""
Renamed options: names removed in 1.23.0, names deprecated in 1.28.0, and the messages every surface gives.
"""
from __future__ import annotations

import difflib
import warnings
from collections.abc import Iterable, Mapping
from typing import Any

RENAMED_IN = "1.21.0"

RENAMED_OPTIONS = {
    "output": "output_dir",
    "incremental": "merge",
    "isolate": "isolate_imports",
}
RENAMED_VALUES = {("alias_style", "compatible"): "legacy"}

REMOVED_IN = "1.30.0"

DEPRECATED_OPTIONS = {
    "resolve_kwargs": "forward_kwargs",
    "resolve_args": "forward_args",
    "forwarded_docs": "forward_docs",
    "forwarded_docs_limit": "forward_docs_limit",
    "inherit_types": "types_from_base",
}


def renamed_message(name: str, *, flag: bool = False) -> str | None:
    """Return ``'X' was renamed to 'Y' in 1.21.0`` for a removed option, else ``None``.

    Parameters
    ----------
    name : str
        A config key or, with *flag*, a command-line flag (``--no-`` forms and ``=value`` included).
    flag : bool
        Write the names as flags (``--output-dir``).

    Examples
    --------
    >>> renamed_message("incremental")
    "'incremental' was renamed to 'merge' in 1.21.0"
    >>> renamed_message("--isolate", flag=True)
    "'--isolate' was renamed to '--isolate-imports' in 1.21.0"
    >>> renamed_message("merge") is None
    True
    """
    key = name.split("=", 1)[0].lstrip("-").replace("-", "_")
    if flag and key.startswith("no_"):
        key = key[3:]
    new = RENAMED_OPTIONS.get(key)
    if new is None:
        return None
    if flag:
        old, now = "--" + key.replace("_", "-"), "--" + new.replace("_", "-")
        return f"{old!r} was renamed to {now!r} in {RENAMED_IN}"
    return f"{name!r} was renamed to {new!r} in {RENAMED_IN}"


def renamed_value_message(option: str, value: object) -> str | None:
    """Return ``'X' was renamed to 'Y' in 1.21.0`` for a removed choice value, else ``None``."""
    new = RENAMED_VALUES.get((option, str(value).strip().lower()))
    return None if new is None else f"{value!r} was renamed to {new!r} in {RENAMED_IN}"


def unknown_option_message(name: str, valid: Iterable[str]) -> str:
    """Return the error text for an unknown config key: the rename, else a "did you mean"."""
    renamed = renamed_message(name)
    if renamed:
        return renamed
    close = difflib.get_close_matches(name, list(valid), n=1)
    hint = f"; did you mean {close[0]!r}?" if close else ""
    return f"Unknown stubpy option {name!r}{hint}"


class StubpyDeprecationWarning(DeprecationWarning):
    """A deprecated stubpy option name or flag."""


def deprecated_message(old: str, new: str) -> str:
    """Return the warning text for the deprecated name *old*, replaced by *new*.

    Examples
    --------
    >>> deprecated_message("resolve_kwargs", "forward_kwargs")
    "'resolve_kwargs' is deprecated, use 'forward_kwargs'; it will be removed in 1.30.0"
    """
    return f"{old!r} is deprecated, use {new!r}; it will be removed in {REMOVED_IN}"


def warn_deprecated(old: str, new: str, stacklevel: int = 3) -> None:
    """Emit the :class:`StubpyDeprecationWarning` for *old*."""
    warnings.warn(deprecated_message(old, new), StubpyDeprecationWarning, stacklevel=stacklevel)


def deprecated_flag(flag: str) -> str | None:
    """Return the current spelling of a deprecated flag (``--no-`` forms included), else ``None``.

    Examples
    --------
    >>> deprecated_flag("--no-resolve-kwargs")
    '--no-forward-kwargs'
    >>> deprecated_flag("--forward-kwargs") is None
    True
    """
    negative = flag.startswith("--no-")
    key = flag[5 if negative else 2:].replace("-", "_")
    new = DEPRECATED_OPTIONS.get(key)
    if new is None:
        return None
    return ("--no-" if negative else "--") + new.replace("_", "-")


def use_current_names(options: Mapping[str, Any], stacklevel: int = 4) -> dict[str, Any]:
    """Return *options* with each deprecated name replaced by its current one, warning for each.

    The list form of ``imports`` moves to ``allow_imports``.  Keys keep their
    dashes or underscores; only the deprecated ones are rewritten.

    Raises
    ------
    TypeError
        If a deprecated name and its replacement are both given.

    Examples
    --------
    >>> import warnings
    >>> with warnings.catch_warnings():
    ...     warnings.simplefilter("ignore")
    ...     use_current_names({"resolve_kwargs": False, "imports": ["numpy"]})
    {'forward_kwargs': False, 'allow_imports': ['numpy']}
    """
    keys = {str(k).replace("-", "_"): k for k in options}
    out: dict[str, Any] = {}
    for key, value in options.items():
        name = str(key).replace("-", "_")
        new = DEPRECATED_OPTIONS.get(name)
        if new is None and name == "imports" and not isinstance(value, str) and isinstance(value, Iterable):
            new, key = "allow_imports", "imports = [...]"
        if new is None:
            out[key] = value
            continue
        if new in keys:
            raise TypeError(f"{key!r} and {new!r} cannot both be given; use only {new!r}")
        warn_deprecated(str(key), new, stacklevel=stacklevel)
        out[new] = value
    return out
