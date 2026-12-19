"""
The argument parser class of the ``stubpy`` command and the command typo check.
"""
from __future__ import annotations

import argparse
import difflib
import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NoReturn

from stubpy.cli._constants import EXIT_USAGE
from stubpy.config._renamed import renamed_message


class Parser(argparse.ArgumentParser):
    """An :class:`argparse.ArgumentParser` that takes no abbreviated flags.

    Errors print one line and a pointer to the ``--help`` of the command that was used.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def parse_args(self, args: Sequence[str] | None = None, namespace: argparse.Namespace | None = None) -> Any:
        ns, extras = self.parse_known_args(args, namespace)
        if extras:
            command = getattr(ns, "command", None)
            choices = getattr(next((a for a in self._actions if isinstance(a, argparse._SubParsersAction)), None), "choices", {})
            target = choices.get(command, self) if command else self
            target.error(unrecognized_message(extras))
        return ns

    def error(self, message: str) -> NoReturn:
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\nsee '{self.prog} --help'\n")


def unrecognized_message(extras: Sequence[str]) -> str:
    """Return the error text for unrecognized arguments: the rename of a removed flag, else the list."""
    for word in extras:
        if word.startswith("-"):
            renamed = renamed_message(word, flag=True)
            if renamed:
                return renamed
    return "unrecognized arguments: " + " ".join(extras)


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
