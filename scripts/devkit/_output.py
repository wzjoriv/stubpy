"""
What every command shares: the -q/--quiet and -v/--verbose flags and the exit codes.
"""

from __future__ import annotations

import functools
import inspect
import os
import shlex
import subprocess
import typing
from typing import Annotated, Any, Callable

import typer

__all__ = ["OK", "FAILED", "USAGE", "flags", "status", "command_line", "say", "detail", "is_quiet", "is_verbose"]

#: Exit codes: everything fine, a check found problems, a usage or configuration error
OK, FAILED, USAGE = 0, 1, 2

_level = 0
Quiet = Annotated[bool, typer.Option("--quiet", "-q", help="Print only problems.")]
Verbose = Annotated[bool, typer.Option("--verbose", "-v", help="Also print each command run.")]


def command_line(argv: list[str]) -> str:
    """``argv`` as one command line, quoted for this platform's shell."""
    return subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)


def status(code: int, usage: tuple[int, ...] = ()) -> int:
    """The devkit exit code for a program's ``code``: 0 stays, ``usage`` codes become 2, any other one 1."""
    return OK if code == 0 else USAGE if code in usage else FAILED


def say(text: str = "") -> None:
    """Print ``text`` unless ``--quiet``."""
    if _level >= 0:
        typer.echo(text)


def detail(text: str) -> None:
    """Print ``text`` only with ``--verbose``."""
    if _level > 0:
        typer.echo(text)


def is_quiet() -> bool:
    """Whether ``--quiet`` is on."""
    return _level < 0


def is_verbose() -> bool:
    """Whether ``--verbose`` is on."""
    return _level > 0


def flags(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Give the command ``fn`` the ``--quiet`` and ``--verbose`` options (both together is a usage error)."""
    signature = inspect.signature(fn)
    hints = _hints(fn)
    params = [p.replace(annotation=hints.get(p.name, p.annotation)) for p in signature.parameters.values()]
    @functools.wraps(fn)
    def command(*args: Any, quiet: bool = False, verbose: bool = False, **kwargs: Any) -> Any:
        global _level
        if quiet and verbose:
            raise typer.BadParameter("--quiet and --verbose cannot be used together")
        _level = -1 if quiet else 1 if verbose else 0
        return fn(*args, **kwargs)

    extra = [inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, default=False, annotation=hint)
             for name, hint in (("quiet", Quiet), ("verbose", Verbose))]
    command.__signature__ = signature.replace(parameters=[*params, *extra])  # type: ignore[attr-defined]
    command.__annotations__ = {**hints, "quiet": Quiet, "verbose": Verbose}
    return command


def _hints(fn: Callable[..., Any]) -> dict[str, Any]:
    """``fn``'s type hints with their ``Annotated`` extras, without the ``Optional`` Python < 3.11 wraps around an
    ``Annotated`` parameter defaulting to None (typer would not see its ``Argument`` / ``Option``)."""
    hints = typing.get_type_hints(fn, include_extras=True)
    for name, hint in hints.items():
        if typing.get_origin(hint) is typing.Union:
            inner = [a for a in typing.get_args(hint) if typing.get_origin(a) is Annotated]
            if inner:
                hints[name] = inner[0]
    return hints
