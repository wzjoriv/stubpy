"""Running a notebook: the kernel, the figure titles it records, the output hook and mimetype dropping."""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import typer

from ..config import ConfigError
from .settings import WHERE

__all__ = ["OutputHook", "execute", "merge_streams", "output_hook"]

OutputHook = Callable[[dict[str, Any]], dict[str, Any]]

REQUIRES: tuple[str, ...] = ("nbformat", "nbclient", "ipykernel")
MISSING = "pip install nbformat nbclient ipykernel (add them to your dev extra)"
TITLES = "application/x-devkit-titles+json"
_CAPTURE = f"""
from IPython import get_ipython as _get


def _devkit_titles(*_):
    import sys
    pyplot = sys.modules.get("matplotlib.pyplot")
    if pyplot is None:
        return
    found = []
    for number in pyplot.get_fignums():
        fig = pyplot.figure(number)
        title = next((ax.get_title() for ax in fig.axes if ax.get_title()), "")
        suptitle = getattr(fig, "_suptitle", None)
        found.append(title or (suptitle.get_text() if suptitle is not None else ""))
    if found:
        from IPython.display import display
        display({{{TITLES!r}: found}}, raw=True)


_get().events.register("post_execute", _devkit_titles)
"""


def output_hook(spec: str | None) -> OutputHook | None:
    """The ``outputs`` hook named by *spec* (``"module:function"``, importable from scripts/), or None."""
    if not spec:
        return None
    module_name, sep, attr = spec.partition(":")
    if not sep or not module_name or not attr:
        raise ConfigError(f"[{WHERE}] outputs: {spec!r} is not 'module:function'")
    try:
        hook = getattr(importlib.import_module(module_name), attr)
    except (ImportError, AttributeError) as exc:
        raise ConfigError(f"[{WHERE}] outputs: cannot load {spec!r}: {exc}") from exc
    if not callable(hook):
        raise ConfigError(f"[{WHERE}] outputs: {spec!r} is not a function")
    return hook  # type: ignore[no-any-return]


def drop_mimetypes(outputs: list[dict[str, Any]], drop: list[str]) -> None:
    """Remove the *drop* mimetypes from rich outputs that would still show something else."""
    for output in outputs:
        data = output.get("data")
        if not data:
            continue
        kept = {kind: value for kind, value in data.items() if kind not in drop}
        if any(kind != "text/plain" for kind in kept) or not any(kind != "text/plain" for kind in data):
            output["data"] = kept


def merge_streams(outputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Join consecutive stream outputs of the same stream: the kernel splits one cell's prints by timing.

    Examples
    --------
    >>> merge_streams([{"output_type": "stream", "name": "stdout", "text": "a\\n"},
    ...                {"output_type": "stream", "name": "stdout", "text": ["b\\n"]}])
    [{'output_type': 'stream', 'name': 'stdout', 'text': 'a\\nb\\n'}]
    """
    merged: list[dict[str, Any]] = []
    for output in outputs:
        last = merged[-1] if merged else None
        if output.get("output_type") == "stream" and last is not None and last.get("output_type") == "stream" \
                and last.get("name") == output.get("name"):
            last["text"] = _joined(last["text"]) + _joined(output["text"])
        else:
            merged.append({**output, "text": _joined(output["text"])} if output.get("output_type") == "stream" else output)
    return merged


def _joined(text: str | list[str]) -> str:
    return text if isinstance(text, str) else "".join(text)


def execute(notebook: dict[str, Any], workdir: Path, timeout: int, kernel: str,
            drop: list[str], hook: OutputHook | None = None) -> dict[str, Any]:
    """Run *notebook* in *workdir* and return it with outputs, stripped of run-specific metadata.

    *hook*, when given, rewrites each rich output's mimetype bundle before *drop* applies.
    """
    try:
        import nbformat
        from nbclient import NotebookClient
    except ImportError as exc:
        typer.echo(MISSING, err=True)
        raise typer.Exit(2) from exc
    setup = {"cell_type": "code", "id": "devkit-setup", "metadata": {}, "source": _CAPTURE,
             "execution_count": None, "outputs": []}
    node = nbformat.from_dict({**notebook, "cells": [setup, *notebook["cells"]]})
    NotebookClient(node, timeout=timeout, kernel_name=kernel, resources={"metadata": {"path": str(workdir)}}).execute()
    result = json.loads(nbformat.writes(node))
    result["cells"].pop(0)
    for cell in result["cells"]:
        cell.get("metadata", {}).pop("execution", None)
        if "outputs" in cell:
            cell["outputs"] = merge_streams(cell["outputs"])
        titles = [item for output in cell.get("outputs", []) for item in output.get("data", {}).get(TITLES, [])]
        cell["outputs"] = [o for o in cell.get("outputs", []) if TITLES not in o.get("data", {})]
        if titles:
            cell["metadata"]["devkit_titles"] = titles
        if hook is not None:
            for output in cell.get("outputs", []):
                if output.get("data"):
                    output["data"] = hook(output["data"])
        drop_mimetypes(cell.get("outputs", []), drop)
    result["metadata"] = notebook["metadata"]
    return result
