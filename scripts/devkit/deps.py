"""
List what the enabled tools need, print the dev extra, install it or check that it is present.
"""

from __future__ import annotations

import functools
import importlib
import importlib.metadata
import importlib.util
import re
import shutil
import subprocess
import sys
from typing import Any

import typer

from ._output import FAILED, command_line, detail, flags, say, status
from .config import REQUIRES as CORE
from .config import settings

__all__ = ["requirements", "externals", "absent_programs", "merged", "missing", "register"]

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_PY_MARKER = re.compile(r"python_version\s*(<|<=|>|>=|==|!=)\s*['\"]([\d.]+)['\"]")
_COMPARE = {
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}


def _name(requirement: str) -> str:
    match = _NAME.match(requirement)
    return re.sub(r"[-_.]+", "-", match.group(0)).lower() if match else requirement


def _applies(requirement: str) -> bool:
    """Whether the ``python_version`` marker of ``requirement`` (if any) holds for this interpreter."""
    marker = requirement.partition(";")[2]
    match = _PY_MARKER.search(marker)
    if match is None:
        return True
    wanted = tuple(int(p) for p in match.group(2).split("."))
    return _COMPARE[match.group(1)](sys.version_info[: len(wanted)], wanted)


@functools.cache
def _modules() -> dict[str, Any]:
    """The enabled tools: table name -> imported module."""
    from ._app import GENERAL

    found = {}
    for key, module in GENERAL.items():
        if key in settings():
            try:
                found[key] = importlib.import_module(f"{__package__}.{module}")
            except ImportError as exc:
                typer.echo(f"{key}: cannot list its requirements until {exc.name or exc} is installed", err=True)
    return found


def _tool_requirements(module: Any, cfg: dict[str, Any]) -> tuple[str, ...]:
    extra = getattr(module, "requires", None)
    return (*getattr(module, "REQUIRES", ()), *(extra(cfg) if extra else ()))


def requirements() -> dict[str, tuple[str, ...]]:
    """Requirement strings per source: ``"core"`` and each enabled tool."""
    found = {"core": tuple(CORE)}
    for key, module in _modules().items():
        found[key] = _tool_requirements(module, settings()[key])
    return found


def externals() -> dict[str, tuple[str, ...]]:
    """External programs per enabled tool."""
    return {key: tuple(getattr(m, "EXTERNAL", ())) for key, m in _modules().items() if getattr(m, "EXTERNAL", ())}


def absent_programs() -> list[str]:
    """The external programs of the enabled tools that are not on ``PATH``, sorted."""
    return sorted({p for programs in externals().values() for p in programs if shutil.which(p) is None})


def merged(by_source: dict[str, tuple[str, ...]]) -> list[str]:
    """Every requirement once per package (the one with a version specifier wins), sorted."""
    chosen: dict[str, str] = {}
    for reqs in by_source.values():
        for req in reqs:
            name = _name(req)
            if name not in chosen or (not re.search(r"[<>=!~]", chosen[name]) and re.search(r"[<>=!~]", req)):
                chosen[name] = req
    return sorted(chosen.values(), key=lambda r: (_name(r), r))


def _importable(name: str) -> bool:
    """Whether a package without installed metadata is still importable (a project run from source via PYTHONPATH)."""
    try:
        return importlib.util.find_spec(name.replace("-", "_").lower()) is not None
    except (ImportError, ValueError):
        return False


def missing(reqs: list[str]) -> list[str]:
    """The requirements (that apply to this interpreter) whose package is not installed."""
    absent = []
    for req in reqs:
        if not _applies(req):
            continue
        try:
            importlib.metadata.version(_name(req))
        except importlib.metadata.PackageNotFoundError:
            if not _importable(_name(req)):
                absent.append(req)
    return absent


def register(app: typer.Typer) -> None:
    """Add the ``deps`` command (always available)."""

    @flags
    def deps(
        install: bool = typer.Option(False, "--install", help="pip install every requirement into this interpreter."),
        check: bool = typer.Option(False, "--check", help="Exit 1 when a requirement is not installed."),
    ) -> None:
        """List what the enabled tools need and print a ready-to-paste dev extra."""
        by_source = requirements()
        reqs = merged(by_source)
        for source, items in by_source.items():
            say(f"{source}: {', '.join(items) or '-'}")
        outside = externals()
        for source, programs in outside.items():
            say(f"{source} (external): {', '.join(programs)}")
        say()
        say("dev = [" + ", ".join(f'"{r}"' for r in reqs) + "]")
        if programs := absent_programs():
            typer.echo(f"not on PATH: {', '.join(programs)}", err=True)
        if install:
            cmd = [sys.executable, "-m", "pip", "install", *reqs]
            detail(command_line(cmd))
            raise typer.Exit(status(subprocess.call(cmd)))
        if check:
            absent = missing(reqs)
            if absent:
                typer.echo(f"missing: {', '.join(absent)}", err=True)
                raise typer.Exit(FAILED)
            say("all requirements installed")

    app.command("deps")(deps)
