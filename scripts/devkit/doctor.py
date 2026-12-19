"""
Check the setup: Python, devkit, pyproject.toml, unknown settings, missing packages and programs.
"""

from __future__ import annotations

import sys
from typing import Any

import typer

from . import deps
from ._output import FAILED, OK, detail, flags, say
from ._version import __version__
from .config import REQUIRES as CORE
from .config import ConfigError, settings
from .paths import PYPROJECT, ROOT, shown

__all__ = ["KEYS", "unknown_settings", "register"]

MIN_PYTHON = (3, 10)

#: The keys of each ``[tool.devkit.<tool>]`` table (``tiers`` and ``logo`` also hold named sub-tables)
KEYS: dict[str, frozenset[str]] = {
    "check": frozenset({"lint", "tests", "docs", "docs_out", "hooks", "omp_threads", "lint_command", "tests_command",
                        "docs_command"}),
    "docs": frozenset({"source", "out", "before"}),
    "docs_i18n": frozenset({"languages", "source", "locales", "templates", "out", "source_language", "skip", "glossary",
                            "reuse", "about"}),
    "build": frozenset({"spec", "dist", "keep", "zip", "version", "before"}),
    "licenses": frozenset({"catalogue", "out", "user_agent"}),
    "diagrams": frozenset({"images"}),
    "stub": frozenset({"targets", "output", "args", "docstring_args"}),
    "tiers": frozenset({"default", "log_dir", "memory_max", "nice", "omp_threads", "runner"}),
    "bench": frozenset({"rounds", "build", "keep_pythonpath", "omp_threads", "pattern"}),
    "version": frozenset({"file", "tag", "also"}),
    "logo": frozenset({"source", "variants", "output", "png_sizes", "formats", "presets"}),
    "notebooks": frozenset({"source", "out", "pattern", "exclude", "timeout", "kernel", "execute", "drop", "outputs",
                            "link_notebooks", "next_links", "readme", "readme_index", "readme_title", "readme_assets",
                            "readme_width", "readme_max_lines"}),
}
TIER_KEYS = frozenset({"help", "args", "parts", "env", "memory_max", "nice", "omp_threads", "runner"})


def _unknown(where: str, table: dict[str, Any], known: frozenset[str], tables: bool = False) -> list[str]:
    found = []
    for key, value in table.items():
        if key in known or (tables and isinstance(value, dict)):
            continue
        found.append(f"[{where}] unknown {'table' if isinstance(value, dict) else 'key'} {key!r}")
    return found


def unknown_settings() -> list[str]:
    """One line per key or table of ``[tool.devkit]`` and its tool tables that the devkit does not know."""
    top = settings()
    found = _unknown("tool.devkit", top, frozenset(KEYS) | {"tools"})
    for name, table in top.items():
        if name not in KEYS or not isinstance(table, dict):
            continue
        where = f"tool.devkit.{name}"
        found += _unknown(where, table, KEYS[name], tables=name == "tiers")
        if name == "tiers":
            for tier, sub in table.items():
                if isinstance(sub, dict):
                    found += _unknown(f"{where}.{tier}", sub, TIER_KEYS)
    return found


def register(app: typer.Typer) -> None:
    """Add the ``doctor`` command (always available, also when the configuration is broken)."""

    @flags
    def doctor() -> None:
        """Check Python, the devkit, pyproject.toml, its devkit settings and the requirements; exit 1 on a problem."""
        problems: list[str] = []

        def row(label: str, text: str) -> None:
            say(f"{label:<13}{text}")

        version = ".".join(str(n) for n in sys.version_info[:3])
        row("python", f"{version} ({sys.executable})")
        if sys.version_info < MIN_PYTHON:
            problems.append(f"python {'.'.join(map(str, MIN_PYTHON))} or later is required")
        row("devkit", __version__)
        detail(f"{'root':<13}{ROOT}")

        try:
            settings()
            row("pyproject", str(shown(PYPROJECT)))
            ready = True
        except ConfigError as exc:
            problems.append(str(exc))
            row("pyproject", "not usable")
            ready = False
        error = getattr(app, "error", None)
        if ready and error is not None:
            problems.append(str(error))
        if ready:
            tools = [key for key in settings() if key in KEYS]
            row("tools", ", ".join(tools) or "none (deps and doctor only)")
            problems += unknown_settings()

        absent = deps.missing(deps.merged(deps.requirements()) if ready else list(CORE))
        row("packages", f"missing: {', '.join(absent)}" if absent else "all installed")
        if absent:
            problems.append(f"missing packages: {', '.join(absent)} (python scripts/dev.py deps --install)")
        if ready:
            programs = deps.absent_programs()
            row("programs", f"not on PATH: {', '.join(programs)}" if programs else "all on PATH")
            if programs:
                problems.append(f"programs not on PATH: {', '.join(programs)}")

        say()
        for line in problems:
            typer.echo(f"problem: {line}")
        say(f"{len(problems)} problem(s)" if problems else "all good")
        raise typer.Exit(FAILED if problems else OK)

    app.command("doctor")(doctor)
