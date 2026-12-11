"""
The argument parser class of the ``stubpy`` command and the command typo check.
"""
from __future__ import annotations

import argparse
import difflib
import importlib.util
import sys
from pathlib import Path
from typing import NoReturn

from stubpy.cli._constants import EXIT_USAGE


class Parser(argparse.ArgumentParser):
    """An :class:`argparse.ArgumentParser` whose errors print one line and a pointer to ``--help``."""

    def error(self, message: str) -> NoReturn:
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\nsee '{self.prog} --help'\n")


def command_typo(word: str, commands: tuple[str, ...]) -> str | None:
    """Return the command *word* looks like a typo of, or ``None``.

    Only a word close to a command name that is neither an existing path
    nor an importable module counts, since ``stubpy <module>`` is valid.

    Examples
    --------
    >>> command_typo("chek", ("generate", "check"))
    'check'
    >>> command_typo("json", ("generate", "check")) is None
    True
    """
    if word.startswith("-") or word in commands:
        return None
    close = difflib.get_close_matches(word, commands, n=1, cutoff=0.75)
    if not close or Path(word).exists():
        return None
    try:
        if importlib.util.find_spec(word) is not None:
            return None
    except (ImportError, ValueError):
        pass
    return close[0]


def unknown_command(word: str, command: str) -> int:
    """Print the "did you mean" error for a mistyped command and return exit code 2."""
    print(f"stubpy: error: unknown command or target {word!r}; did you mean {command!r}?", file=sys.stderr)
    return EXIT_USAGE
