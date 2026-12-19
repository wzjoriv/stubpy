"""
Stub tools: write and check .pyi stubs, and keep hand-written stubs of compiled modules in step with them, all
through stubpy.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from typing import Annotated, Any

import typer

from ._output import USAGE, command_line, detail, flags, status
from .config import typed
from .paths import ROOT

__all__ = ["register"]

WHERE = "tool.devkit.stub"
#: 1.7 brings ``docstrings list`` and ``docstrings verify``
REQUIRES: tuple[str, ...] = ("stubpy>=1.7",)
EXTERNAL: tuple[str, ...] = ()
MISSING = "pip install 'stubpy>=1.7' (add it to your dev extra)"
_HELP = {"help_option_names": ["-h", "--help"]}
_PASS_THROUGH = {**_HELP, "ignore_unknown_options": True}
Extra = Annotated[list[str] | None, typer.Argument(help="stubpy arguments instead of the configured ones.")]


def _stubpy(argv: list[str]) -> int:
    """Run ``python -m stubpy <argv>`` from the repository root; exit 2 with a clear message when stubpy is absent."""
    if importlib.util.find_spec("stubpy") is None:
        typer.echo(MISSING, err=True)
        raise typer.Exit(USAGE)
    cmd = [sys.executable, "-m", "stubpy", *argv]
    detail(command_line(cmd))
    code = subprocess.call(cmd, cwd=ROOT)
    return code if code == USAGE else status(code)


def register(app: typer.Typer, cfg: dict[str, Any]) -> None:
    """Add the ``stub`` command group, configured by ``[tool.devkit.stub]`` (``cfg``)."""
    targets = [str(t) for t in typed(cfg, "targets", list, [], WHERE)]
    output = typed(cfg, "output", str, "", WHERE)
    args = [str(a) for a in typed(cfg, "args", list, [], WHERE)]
    doc_args = [str(a) for a in typed(cfg, "docstring_args", list, [], WHERE)]
    base = [*(["-o", output] if output else []), *args]

    group = typer.Typer(help="Write, check and docstring-sync .pyi stubs (stubpy).", no_args_is_help=True,
                        add_completion=False, context_settings=_HELP)
    docstrings = typer.Typer(help="Hand-written stubs of compiled modules: docstrings, names and parameters.",
                             no_args_is_help=True, add_completion=False, context_settings=_HELP)

    @group.command("generate", context_settings=_PASS_THROUGH)
    @flags
    def generate(extra: Extra = None) -> None:
        """Write the stubs of the configured targets (stubpy generate); ``-m pkg._native`` starts a compiled one."""
        raise typer.Exit(_stubpy(["generate", *(extra or targets), *base]))

    @group.command("check", context_settings=_PASS_THROUGH)
    @flags
    def check(extra: Extra = None) -> None:
        """Exit 1 when the stubs on disk are stale, showing the diff (stubpy check --diff)."""
        raise typer.Exit(_stubpy(["check", "--diff", *(extra or targets), *base]))

    def docstring_command(action: str, summary: str) -> None:
        @flags
        def command(extra: Extra = None) -> None:
            raise typer.Exit(_stubpy(["docstrings", action, *(extra or doc_args)]))

        command.__doc__ = summary
        docstrings.command(action, context_settings=_PASS_THROUGH)(command)

    docstring_command("sync", "Write the docstrings of the compiled modules into their stubs.")
    docstring_command("check", "Exit 1 when a stub's docstrings are out of date.")
    docstring_command("verify", "Exit 1 when a stub's public names or parameters differ from its module's.")
    docstring_command("list", "List the stubs and the modules they pair with.")
    group.add_typer(docstrings, name="docstrings")
    app.add_typer(group, name="stub")
