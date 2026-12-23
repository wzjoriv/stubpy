"""
Removed option names and the error every surface gives for them: the name that replaced each one.
"""
from __future__ import annotations

import difflib
from collections.abc import Iterable

RENAMED_OPTIONS: dict[str, tuple[str, str]] = {
    "output": ("output_dir", "1.21.0"),
    "incremental": ("merge", "1.21.0"),
    "isolate": ("isolate_imports", "1.21.0"),
    "resolve_kwargs": ("forward_kwargs", "1.28.0"),
    "resolve_args": ("forward_args", "1.28.0"),
    "forwarded_docs": ("forward_docs", "1.28.0"),
    "forwarded_docs_limit": ("forward_docs_limit", "1.28.0"),
    "inherit_types": ("types_from_base", "1.28.0"),
}
RENAMED_VALUES = {("alias_style", "compatible"): ("legacy", "1.21.0")}

IMPORTS_LIST_MESSAGE = "'imports = [...]' was renamed to 'allow_imports' in 1.28.0"


def renamed_message(name: str, *, flag: bool = False) -> str | None:
    """Return ``'X' was renamed to 'Y' in <version>`` for a removed option, else ``None``.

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
    >>> renamed_message("--no-resolve-kwargs", flag=True)
    "'--resolve-kwargs' was renamed to '--forward-kwargs' in 1.28.0"
    >>> renamed_message("merge") is None
    True
    """
    key = name.split("=", 1)[0].lstrip("-").replace("-", "_")
    if flag and key.startswith("no_"):
        key = key[3:]
    renamed = RENAMED_OPTIONS.get(key)
    if renamed is None:
        return None
    new, version = renamed
    if flag:
        old, now = "--" + key.replace("_", "-"), "--" + new.replace("_", "-")
        return f"{old!r} was renamed to {now!r} in {version}"
    return f"{name!r} was renamed to {new!r} in {version}"


def renamed_value_message(option: str, value: object) -> str | None:
    """Return ``'X' was renamed to 'Y' in <version>`` for a removed choice value, else ``None``."""
    renamed = RENAMED_VALUES.get((option, str(value).strip().lower()))
    return None if renamed is None else f"{value!r} was renamed to {renamed[0]!r} in {renamed[1]}"


def unknown_option_message(name: str, valid: Iterable[str]) -> str:
    """Return the error text for an unknown config key: the rename, else a "did you mean"."""
    renamed = renamed_message(name)
    if renamed:
        return renamed
    close = difflib.get_close_matches(name, list(valid), n=1)
    hint = f"; did you mean {close[0]!r}?" if close else ""
    return f"Unknown stubpy option {name!r}{hint}"
