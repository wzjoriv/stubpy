"""``dev.py notebooks``: Jupyter notebooks (with outputs) from plain .py lessons split at ``# %%`` markers.
Settings: ``[tool.devkit.notebooks]`` (see ``settings``).

    dev.py notebooks build [names]          # a notebook per lesson, run so the outputs are saved (--no-run: cells only)
    dev.py notebooks check                  # exit 1 when a notebook is missing, stale, or a link is broken
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Annotated, Any

import typer

from .._output import FAILED, flags, say
from ..paths import shown
from .cells import cells_of
from .convert import dump, notebook, notebook_of, sources
from .running import MISSING, REQUIRES, OutputHook, drop_mimetypes, execute, output_hook
from .links import broken, relinked
from .readme import readme_of, write_indexes, write_readme
from .settings import DEFAULT_KERNEL, DEFAULT_TIMEOUT, WHERE, Settings, load

__all__ = ["DEFAULT_KERNEL", "DEFAULT_TIMEOUT", "EXTERNAL", "MISSING", "REQUIRES", "WHERE", "OutputHook", "cells_of",
           "drop_mimetypes", "dump", "execute", "notebook_of", "output_hook", "readme_of", "register", "relinked", "sources"]

EXTERNAL: tuple[str, ...] = ()
_HELP = {"help_option_names": ["-h", "--help"]}


def _workspace(s: Settings, script: Path, work: Path) -> Path:
    """Where the notebook runs: a copy of the script's own folder when it has one, so it can read its files."""
    if script.parent != s.source:
        shutil.copytree(script.parent, work, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("*.ipynb", "__pycache__"))
    return work


def register(app: typer.Typer, cfg: dict[str, Any]) -> None:
    """Add the ``notebooks`` command group, configured by ``[tool.devkit.notebooks]`` (``cfg``)."""
    s = load(cfg)
    group = typer.Typer(help="Build Jupyter notebooks from the .py lessons (cells split at '# %%').",
                        no_args_is_help=True, add_completion=False, context_settings=_HELP)

    @group.command("build")
    @flags
    def build(
        names: Annotated[list[str] | None, typer.Argument(help="Only these scripts (stem, file or folder name).")] = None,
        no_run: Annotated[bool, typer.Option("--no-run", help="Write the cells without running them.")] = False,
    ) -> None:
        """Write each script's notebook (beside it, or in <out>), run so the outputs are saved."""
        chosen = s.scripts(names)
        s.out.mkdir(parents=True, exist_ok=True)
        for script in chosen:
            for link in broken(script):
                typer.echo(f"warning: {shown(script)}: link target not found: {link}", err=True)
            built = notebook(s, script)
            if s.execute and not no_run:
                with tempfile.TemporaryDirectory(prefix="devkit-nb-") as work:
                    built = execute(built, _workspace(s, script, Path(work)), s.timeout, s.kernel, s.drop,
                                    output_hook(s.hook_spec))
            written = s.target(script)
            written.write_text(dump(built), encoding="utf-8", newline="\n")
            say(f"wrote {shown(written)}")
            if s.readme:
                say(f"wrote {shown(write_readme(s, script, built))}")
        if s.readme_index:
            for index in write_indexes(s):
                say(f"wrote {shown(index)}")
        say(f"{len(chosen)} notebook(s) built")

    @group.command("check")
    @flags
    def check() -> None:
        """Exit 1 when a notebook is missing or its cells differ from its script (outputs are not compared)."""
        stale = []
        missing = 0
        for script in s.scripts(None):
            for link in broken(script):
                missing += 1
                typer.echo(f"broken link: {shown(script)}: {link}", err=True)
            written = s.target(script)
            want = sources(notebook(s, script))
            have = sources(json.loads(written.read_text(encoding="utf-8"))) if written.is_file() else None
            if have != want:
                stale.append(written)
                typer.echo(f"stale: {shown(written)}", err=True)
        if stale:
            typer.echo(f"{len(stale)} notebook(s) out of date: run `notebooks build`", err=True)
        if stale or missing:
            raise typer.Exit(FAILED)
        say("notebooks up to date")

    app.add_typer(group, name="notebooks")
