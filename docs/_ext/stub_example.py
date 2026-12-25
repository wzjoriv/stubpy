"""
``stub-example``: a source snippet and the stub stubpy writes for it, generated at build time.

.. code-block:: rst

   .. stub-example::
      :name: shapes.py

      class Shape:
          def __init__(self, color: str = "black"): ...

A snippet of several files starts each with a ``# path.py`` line (``# pkg/_types.py``); folders get an empty
``__init__.py`` unless the snippet has one. The stub is of the file ``:name:`` names, the last one by default.

Options: ``:name:`` the file name (``example.py``), ``:imports:`` import the module instead of reading only its
source, ``:caption:`` the stub's caption (the file's ``.pyi``), ``:hide-source:`` show only the stub (the source is shown above it), ``:show:`` the top-level names of the stub to show (all by default; imports are then left out), ``:config:`` a
dict of further :class:`stubpy.Config` fields (``{"forward_kwargs": False}``). A failed or warning
run is reported as a build warning, so ``-W`` stops the build.

``merge-example``: a stub on disk with merge markers (a ``# name.pyi`` part) and what regenerating it from the
source (the ``# name.py`` parts) makes of it, merged at build time. Options: ``:name:``, ``:imports:``, and
``:show-source:`` to show the source too.
"""

from __future__ import annotations

import ast
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from docutils import nodes
from docutils.parsers.rst import directives
from sphinx.directives.code import container_wrapper
from sphinx.util.docutils import SphinxDirective

import stubpy
from stubpy.merge import merge_stubs

_CACHE: dict[tuple[str, str, bool, str], str] = {}


def _config(text: str) -> dict[str, Any]:
    value = ast.literal_eval(text)
    if not isinstance(value, dict):
        raise ValueError(f":config: must be a dict, not {type(value).__name__}")
    return value


_FILE_HEADER = re.compile(r"^# ([\w/]+\.pyi?)$", re.M)


def split_files(source: str, name: str) -> dict[str, str]:
    """*source* as ``{path: text}``: one file per ``# path.py`` header line, or the whole of it as *name*."""
    if not _FILE_HEADER.match(source.lstrip("\n")):
        return {name: source}
    parts = _FILE_HEADER.split(source.lstrip("\n"))[1:]
    return {path: text.strip("\n") + "\n" for path, text in zip(parts[::2], parts[1::2], strict=True)}


def target_of(files: dict[str, str], name: str | None) -> str:
    """The file a stub is made of: *name* when given, else the last one."""
    if name is None:
        return list(files)[-1]
    if name not in files:
        raise ValueError(f":name: {name} is not one of the files ({', '.join(files)})")
    return name


def stub_of(source: str, name: str | None = None, *, imports: bool = False,
            config: dict[str, Any] | None = None) -> str:
    """The stub stubpy writes for *source* (see :func:`split_files`); raises ``RuntimeError`` on errors or warnings."""
    key = (source, name or "", imports, repr(sorted((config or {}).items())))
    if key in _CACHE:
        return _CACHE[key]
    files = split_files(source, name or "example.py")
    target = target_of(files, name)
    tops = {Path(p).parts[0].removesuffix(".py") for p in files}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for path, text in files.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text, encoding="utf-8")
        if len(files) > 1:
            for package in {(root / p).parent for p in files} - {root}:
                (package / "__init__.py").touch(exist_ok=True)
        try:
            result = stubpy.render(root / target,
                                   config=stubpy.Config(imports="all" if imports else "none", **(config or {})))
        finally:
            for module in [m for m in sys.modules if m.split(".")[0] in tops]:
                del sys.modules[module]
    problems = result.errors + result.warnings
    if not result.ok or problems:
        raise RuntimeError("; ".join(d.message for d in problems) or "generation failed")
    _CACHE[key] = result.text
    return result.text


def excerpt(stub: str, names: list[str]) -> str:
    """The top-level definitions of *stub* named in *names*, in stub order; raises ``ValueError`` for a missing one."""
    lines = stub.splitlines()
    parts: list[tuple[bool, str]] = []
    found: set[str] = set()
    for node in ast.parse(stub).body:
        name = getattr(node, "name", None) or next(
            (t.id for t in getattr(node, "targets", [getattr(node, "target", None)]) if isinstance(t, ast.Name)), None)
        if name not in names:
            continue
        found.add(name)
        first = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
        parts.append((isinstance(node, ast.ClassDef), "\n".join(lines[first - 1:node.end_lineno])))
    if missing := [n for n in names if n not in found]:
        raise ValueError(f"not in the stub: {', '.join(missing)}")
    out = ""
    for i, (is_class, text) in enumerate(parts):
        if i:
            out += "\n\n" if is_class or parts[i - 1][0] else "\n"
        out += text
    return out + "\n"


def _names(text: str) -> list[str]:
    return [n.strip() for n in text.split(",") if n.strip()]


class StubExample(SphinxDirective):
    has_content = True
    option_spec = {"name": directives.unchanged, "imports": directives.flag, "hide-source": directives.flag, "caption": directives.unchanged, "show": _names, "config": _config}

    def _block(self, code: str, caption: str) -> nodes.Node:
        block = nodes.literal_block(code, code, language="python")
        self.set_source_info(block)
        return container_wrapper(self, block, caption)

    def run(self) -> list[nodes.Node]:
        source = "\n".join(self.content).strip("\n") + "\n"
        name = self.options.get("name")
        try:
            files = split_files(source, name or "example.py")
            target = target_of(files, name)
            stub = stub_of(source, name, imports="imports" in self.options, config=self.options.get("config"))
            if "show" in self.options:
                stub = excerpt(stub, self.options["show"])
        except (RuntimeError, ValueError, OSError) as exc:
            return [self.state.document.reporter.warning(f"stub-example {name or ''}: {exc}", line=self.lineno)]
        caption = target if len(files) == 1 else "Source"
        shown = self._block(stub.rstrip("\n"),
                            self.options.get("caption") or Path(target).with_suffix(".pyi").as_posix())
        return [shown] if "hide-source" in self.options else [self._block(source.rstrip("\n"), caption), shown]


def merged_of(files: dict[str, str], name: str | None = None, *, imports: bool = False) -> tuple[str, str, str]:
    """``(path, existing, merged)``: the one ``.pyi`` among *files* (the stub on disk) merged with the stub stubpy
    writes for the ``.py`` files; raises ``RuntimeError`` on a merge error or warning."""
    stubs = [p for p in files if p.endswith(".pyi")]
    if len(stubs) != 1:
        raise ValueError("a merge-example needs exactly one ``# name.pyi`` part (the stub on disk)")
    sources = {p: t for p, t in files.items() if p not in stubs}
    if not sources:
        raise ValueError("a merge-example needs the source (``# name.py`` parts)")
    target = target_of(sources, name)
    text = next(iter(sources.values())) if len(sources) == 1 else "".join(f"# {p}\n{t}" for p, t in sources.items())
    result = merge_stubs(files[stubs[0]], stub_of(text, target, imports=imports))
    problems = [n.message for n in result.notes if n.level in ("error", "warning")]
    if problems or result.text is None:
        raise RuntimeError("; ".join(problems) or "the merge left the stub unchanged")
    return stubs[0], files[stubs[0]], result.text


class MergeExample(StubExample):
    """``merge-example``: the stub on disk (a ``# name.pyi`` part) and what regenerating it from the source
    (the ``# name.py`` parts, not shown unless ``:show-source:``) makes of it, merged at build time."""
    option_spec = {"name": directives.unchanged, "imports": directives.flag, "show-source": directives.flag}

    def run(self) -> list[nodes.Node]:
        source = "\n".join(self.content).strip("\n") + "\n"
        try:
            files = split_files(source, "example.py")
            path, existing, merged = merged_of(files, self.options.get("name"), imports="imports" in self.options)
        except (RuntimeError, ValueError, OSError) as exc:
            return [self.state.document.reporter.warning(f"merge-example: {exc}", line=self.lineno)]
        shown = [self._block(existing.rstrip("\n"), f"{path} (yours)"),
                 self._block(merged.rstrip("\n"), f"{path} after the next run")]
        if "show-source" in self.options:
            code = "".join(f"# {p}\n{t}" for p, t in files.items() if p != path)
            shown.insert(0, self._block(code.rstrip("\n"), "Source"))
        return shown


def setup(app: Any) -> dict[str, Any]:
    app.add_directive("stub-example", StubExample)
    app.add_directive("merge-example", MergeExample)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
