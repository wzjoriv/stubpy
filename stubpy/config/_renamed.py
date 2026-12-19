"""
Option names and values removed in 1.23.0, and the one message every surface gives for them.
"""
from __future__ import annotations

import difflib
from collections.abc import Iterable

RENAMED_IN = "1.21.0"

RENAMED_OPTIONS = {
    "output": "output_dir",
    "incremental": "merge",
    "isolate": "isolate_imports",
}
RENAMED_VALUES = {("alias_style", "compatible"): "legacy"}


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
