"""
devkit: project-agnostic developer tools behind one typer app, configured by [tool.devkit].

The app loads on first use of ``make_app`` or ``GENERAL``, so a submodule that needs neither (``devkit.sphinx_nav``,
loaded by Sphinx) imports without typer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ._version import __version__

if TYPE_CHECKING:
    from ._app import GENERAL, make_app

__all__ = ["GENERAL", "__version__", "make_app"]


def __getattr__(name: str) -> Any:
    if name in ("GENERAL", "make_app"):
        from . import _app

        return getattr(_app, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
