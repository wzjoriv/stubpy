"""The header as built from scanning a stub against the imports its recorded bindings imply (groundwork for P5).

Today the header is assembled from scans of the body; P5 builds it from ``ctx.bindings`` alone.  This test runs
the corpora and sorts every difference between the two into the known categories, so a new kind of difference
(one the bindings would get wrong) fails here before P5 switches over.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import stubpy
from stubpy import Config
from stubpy._constants import MODERN_HOMES
from stubpy.analysis.imports import code_only
from stubpy.core import _compiled, pipeline
from stubpy.core._stubtext.imports import ImportEntry, ImportSet, parse_entries
from tests.compiled.test_rasterlib import _importable

CORPORA = Path(__file__).resolve().parents[2] / "corpora"
DRAWLIB = CORPORA / "drawlib" / "drawlib"
RASTERLIB = CORPORA / "rasterlib" / "rasterlib"
SUPPLIED = {"typing", "typing_extensions", "abc", "enum", "dataclasses", "functools", *MODERN_HOMES.values()}
_WORD_RE = re.compile(r"\b[A-Za-z_]\w*\b")
_BARE_RE = re.compile(r"(?<![\w.])[A-Za-z_]\w*\b")


def _by_name(statements) -> dict[str, ImportEntry]:
    return {e.bound: e for s in statements for e in parse_entries(s)}


def _implied(statements: list[str], ctx) -> dict[str, ImportEntry]:
    """The imports *statements* give once retargeted to the run's Python version, as the header's are."""
    imports = ImportSet()
    for stmt in statements:
        imports.add(stmt)
    imports.retarget(ctx.config.target_version)
    return _by_name(["\n".join(imports.lines())])


def _spelled(entry: ImportEntry) -> str:
    head = f"from {entry.module} import {entry.name}" if entry.module is not None else f"import {entry.name}"
    return head + (f" as {entry.asname}" if entry.asname else "")


def _compare(monkeypatch, out: Path, package: Path, config: Config) -> dict[str, list[tuple[str, str]]]:
    """Generate *package* and return each category of header/bindings difference with ``(module, import)`` cases."""
    seen: dict[int, tuple] = {}
    for module in (pipeline, _compiled):
        def spy(body, ctx, mod, name, import_map, reexports=None, *args, _real=module.build_header, **kwargs):
            lines = _real(body, ctx, mod, name, import_map, reexports, *args, **kwargs)
            seen[id(ctx)] = (ctx, name, body, lines, dict(ctx.bindings), set(import_map.values()),
                             list(reexports or []))
            return lines

        monkeypatch.setattr(module, "build_header", spy)
    report = stubpy.generate(str(package), str(out), config=config)
    assert report.ok, report.summary()
    found: dict[str, list[tuple[str, str]]] = {}
    for ctx, name, body, lines, bindings, source, reexports in seen.values():
        code = code_only(body)
        words, bare = set(_WORD_RE.findall(code)), set(_BARE_RE.findall(code))
        header = _by_name(line for line in lines if line.startswith(("import ", "from ")))
        implied = _implied([b.statement for root, b in bindings.items() if root.split(".")[0] in words], ctx)
        source_names, reexported = _by_name(source), _by_name(reexports)
        for bound, entry in header.items():
            if bound in implied and implied[bound] == entry:
                continue
            if bound in reexported:
                kind = "re-export"
            elif entry.name == "*":
                kind = "star import"
            elif bound not in implied and bound not in bare:
                kind = "dotted use only"
            elif bound in source_names and source_names[bound].module == entry.module:
                kind = "source import" if bound not in implied else "source import wins over binding"
            elif entry.module in SUPPLIED or entry.name in SUPPLIED:
                kind = "supplied by scanning" if bound not in implied else "supplied wins over binding"
            else:
                kind = "unclassified header" if bound not in implied else "unclassified conflict"
            found.setdefault(kind, []).append((name, _spelled(entry)))
        for bound, entry in implied.items():
            if bound not in header:
                found.setdefault("binding dropped", []).append((name, _spelled(entry)))
    return found


# "dotted use only": the scanners import a name the body writes only as ``typing.X`` (an unused import that
# building the header from bindings will drop).
KNOWN = {"re-export", "star import", "dotted use only"}


@pytest.mark.parametrize("package, imports", [
    pytest.param(DRAWLIB, "all", id="drawlib"),
    pytest.param(DRAWLIB, "none", id="drawlib-no-import"),
    pytest.param(RASTERLIB, "all", id="rasterlib",
                 marks=pytest.mark.skipif(not _importable(), reason="rasterlib's extensions are not built")),
])
def test_header_differs_from_bindings_only_in_known_ways(monkeypatch, tmp_path, package, imports):
    found = _compare(monkeypatch, tmp_path, package, Config(imports=imports))
    for kind, cases in sorted(found.items()):
        print(f"{kind}: {len(cases)}", *sorted(set(cases))[:3], sep="\n  ")
    assert set(found) <= KNOWN, {k: v for k, v in found.items() if k not in KNOWN}
