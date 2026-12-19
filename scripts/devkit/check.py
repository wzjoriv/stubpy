"""
Run lint, tests, the docs build and the project's own checks one after another; non-zero when one fails.
The steps run in the environment of ``dev.py test`` (``devkit.tiers.environment``).
"""

from __future__ import annotations

import shlex
import subprocess
import sys
from typing import Annotated, Any

import typer

from ._output import FAILED, OK, USAGE, command_line, detail, flags, is_quiet, say
from .config import ConfigError, root_path, section, typed
from .hooks import hooks
from .paths import ROOT
from .tiers import Tier, environment, interpreter, runner_of

__all__ = ["register"]

WHERE = "tool.devkit.check"
REQUIRES: tuple[str, ...] = ("ruff>=0.6", "pytest>=7.0")
EXTERNAL: tuple[str, ...] = ()
Docs = Annotated[bool, typer.Option("--docs/--no-docs", help="Also build the docs (warnings fail).")]
KeepPath = Annotated[bool, typer.Option("--keep-pythonpath", help="Keep PYTHONPATH (test against another checkout).")]


def _commands(cfg: dict[str, Any], key: str) -> list[list[str]] | None:
    """The commands of ``key``: one (a list of strings, or a string) or several (a list of those); ``None`` if absent."""
    value = typed(cfg, key, (list, str), None, WHERE)
    if value is None:
        return None
    if isinstance(value, str) or all(isinstance(item, str) for item in value):
        value = [value]
    steps = [shlex.split(item) if isinstance(item, str) else item for item in value]
    if not steps or not all(step and all(isinstance(a, str) for a in step) for step in steps):
        raise ConfigError(f"[{WHERE}] {key} must be a command (a list of strings) or a list of commands")
    return [[interpreter(a) for a in step] for step in steps]


def requires(cfg: dict[str, Any]) -> tuple[str, ...]:
    """Sphinx too, when the ``docs`` key is set."""
    return ("sphinx",) if cfg.get("docs") else ()


def register(app: typer.Typer, cfg: dict[str, Any]) -> None:
    """Add the ``check`` command, configured by ``[tool.devkit.check]`` (``cfg``)."""
    lint = typed(cfg, "lint", list, [], WHERE)
    tests = typed(cfg, "tests", list, None, WHERE)
    docs = typed(cfg, "docs", str, "", WHERE)
    docs_out = typed(cfg, "docs_out", str, "docs/_build/html", WHERE)
    extra = typed(cfg, "hooks", list, [], WHERE)
    omp = typed(cfg, "omp_threads", int, 0, WHERE)  # 0: as it is
    own = {name: _commands(cfg, f"{name}_command") for name in ("lint", "tests", "docs")}
    runner = runner_of(section("tiers") or {}, WHERE)

    def run(name: str, cmd: list[str], env: dict[str, str]) -> int:
        detail(command_line(cmd))
        try:
            done = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=is_quiet(), text=True, encoding="utf-8",
                                  errors="replace")
        except FileNotFoundError:
            typer.echo(f"devkit: cannot run {cmd[0]!r}: not found", err=True)
            raise typer.Exit(USAGE) from None
        if is_quiet() and done.returncode != 0:
            typer.echo(f"── {name}\n{done.stdout}{done.stderr}", nl=False)
        return done.returncode

    @flags
    def check(docs_too: Docs = True, keep_pythonpath: KeepPath = False) -> None:
        """Lint, tests, docs without warnings and the project's own checks; exit 1 when one fails."""
        env = environment(Tier("check", omp_threads=omp), keep_pythonpath)
        steps: list[tuple[str, list[str]]] = []

        def add(name: str, commands: list[list[str]] | None, default: list[str] | None) -> None:
            if commands is None and default is not None:
                commands = [default]
            for i, cmd in enumerate(commands or [], 1):
                steps.append((name if len(commands or []) == 1 else f"{name} {i}", cmd))

        add("ruff", own["lint"], [sys.executable, "-m", "ruff", "check", *lint] if lint else None)
        add("tests", own["tests"], [*runner, *tests] if tests is not None else None)
        if docs_too:
            add("docs", own["docs"], [sys.executable, "-m", "sphinx", "-b", "html", "-q", "-W", "-E", root_path(docs),
                                      root_path(docs_out)] if docs else None)
        if not steps and not extra:
            typer.echo("devkit: warning: [tool.devkit.check] has nothing to run (set lint, tests, docs, hooks or a "
                       "*_command)", err=True)
            raise typer.Exit(OK)
        failed = []
        for name, cmd in steps:
            say(f"── {name}")
            if run(name, cmd, env) != 0:
                failed.append(name)
        for name, fn in hooks(extra, WHERE):
            say(f"── {name}")
            problems = fn() or []
            for line in problems:
                typer.echo(f"  {line}")
            if problems:
                failed.append(name)
        if failed:
            typer.echo(f"failed: {', '.join(failed)}")
        else:
            say("all good")
        raise typer.Exit(FAILED if failed else OK)

    app.command("check")(check)
