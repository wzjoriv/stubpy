"""
devkit: project-agnostic developer tools behind one typer app, configured by [tool.devkit].
"""

from __future__ import annotations

import importlib
import sys
from typing import Annotated, Any

import typer

from . import deps, doctor
from ._output import USAGE
from ._version import __version__
from .config import ConfigError, project_name, section, settings, typed
from .paths import ROOT, SCRIPTS

__all__ = ["GENERAL", "__version__", "make_app"]

#: Commands that still run when the configuration is broken
_SELF_CHECKS = frozenset({"doctor", "--version"})

#: The general tools: ``[tool.devkit.<key>]`` table -> module of this package. Each module has
#: ``register(app, cfg)``, adding its commands to ``app`` from its table ``cfg``.
GENERAL: dict[str, str] = {
    "check": "check",
    "docs": "docs",
    "docs_i18n": "docs_i18n",
    "build": "build",
    "licenses": "licenses",
    "diagrams": "diagrams",
    "stub": "stub",
    "tiers": "tiers",
    "bench": "bench",
    "version": "version",
    "logo": "logo",
    "notebooks": "notebooks",
}


def _project_tool(app: typer.Typer, spec: str) -> None:
    """Add the project tool ``spec`` (``"module:attribute"``) to ``app``."""
    module_name, sep, attr = spec.partition(":")
    if not sep or not module_name or not attr:
        raise ConfigError(f"[tool.devkit] tools: {spec!r} is not 'module:attribute'")
    try:
        obj = getattr(importlib.import_module(module_name), attr)
    except (ImportError, AttributeError) as exc:
        raise ConfigError(f"[tool.devkit] tools: cannot load {spec!r} from {SCRIPTS}: {exc}") from exc
    if isinstance(obj, typer.Typer):
        app.add_typer(obj, name=obj.info.name or module_name.split(".")[0].replace("_", "-"))
    elif callable(obj):
        app.command(attr.replace("_", "-"))(obj)
    else:
        raise ConfigError(f"[tool.devkit] tools: {spec!r} is neither a typer.Typer nor a function")


def _never_fail_on_encoding() -> None:
    """A code-page console or a redirected stream (Windows: cp1252) shows "?" for a character it cannot encode
    (a tool's "──" heading, a test's output) instead of raising after the work is done."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")


def _missing_package(app: typer.Typer, key: str, exc: ImportError) -> None:
    """Stand in for a tool whose packages are not installed, so the other tools and ``deps`` keep working."""

    def unavailable() -> None:
        typer.echo(f"devkit: [tool.devkit.{key}] needs {exc.name or exc}: python scripts/dev.py deps --install",
                   err=True)
        raise typer.Exit(USAGE)

    unavailable.__doc__ = f"Unavailable: {exc.name or exc} is not installed (dev.py deps --install)."
    app.command(key.replace("_", "-"), context_settings={"ignore_unknown_options": True,
                                                         "allow_extra_args": True})(unavailable)


class _App(typer.Typer):
    """A typer app that reports a bad ``[tool.devkit]`` setting or hook as a message (exit 2), not a traceback."""

    error: ConfigError | None = None

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        try:
            if self.error is not None and not _SELF_CHECKS.intersection(sys.argv[1:2]):
                raise self.error
            return super().__call__(*args, **kwargs)
        except ConfigError as exc:
            typer.echo(f"devkit: {exc}", err=True)
            raise SystemExit(USAGE) from None


def _populate(app: _App) -> None:
    deps.register(app)
    doctor.register(app)
    if section("pyi") is not None:
        raise ConfigError("[tool.devkit.pyi] was renamed [tool.devkit.stub] (the tool now runs stubpy)")
    for key, module in GENERAL.items():
        cfg = section(key)
        if cfg is None:
            continue
        try:
            tool = importlib.import_module(f"{__name__}.{module}")
        except ImportError as exc:
            _missing_package(app, key, exc)
            continue
        tool.register(app, cfg)
    for spec in typed(settings(), "tools", list, [], "tool.devkit"):
        _project_tool(app, spec)


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"devkit {__version__}")
        raise typer.Exit()


def _warn_unknown() -> None:
    """Warn about unknown ``[tool.devkit]`` keys and tables (``doctor`` lists them itself)."""
    if sys.argv[1:2] == ["doctor"] or {"-q", "--quiet"}.intersection(sys.argv[1:]):
        return
    try:
        lines = doctor.unknown_settings()
    except ConfigError:
        return
    for line in lines:
        typer.echo(f"devkit: warning: {line}", err=True)


def make_app() -> typer.Typer:
    """The developer app: the enabled general tools and the project's own tools."""
    _never_fail_on_encoding()
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))  # project tools import by their folder name
    try:
        name = project_name()
    except ConfigError:
        name = ROOT.name
    app = _App(
        help=f"Developer tools of {name}.",
        no_args_is_help=True,
        add_completion=False,
        context_settings={"help_option_names": ["-h", "--help"]},
    )

    @app.callback()
    def main(
        version: Annotated[bool, typer.Option("--version", callback=_show_version, is_eager=True,
                                              help="Show the devkit version and exit.")] = False,
    ) -> None:
        pass

    try:
        _populate(app)
    except ConfigError as exc:
        app.error = exc
    else:
        _warn_unknown()
    return app
