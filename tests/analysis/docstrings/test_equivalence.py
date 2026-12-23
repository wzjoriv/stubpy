"""
The live docstring parsers agree with the frozen copy in ``_legacy`` on every docstring in the repository.

A redesign of the parsers must keep this passing; a difference it means to make goes in ``CHANGED``.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from stubpy.analysis.docstrings import params, parse_docstring_types

from . import _legacy
from ._legacy import params as legacy_params

HERE = Path(__file__).resolve().parent  # the parser tests pin their own cases
ROOT = HERE.parents[2]
SOURCES = ("stubpy", "corpora", "tests")
CHANGED: dict[str, set[str]] = {  # check name -> docstrings (by first line) allowed to differ
    # 1.34.0: types come from the section scanners (corpora/drawlib/drawlib/sketches.py)
    "types": {"Outline a sketch.", "Trace points.", "Hatch an area."},
}


def _texts() -> list[str]:
    found: set[str] = set()
    for top in SOURCES:
        for path in sorted((ROOT / top).rglob("*.py")):
            if path.parent == HERE or HERE in path.parents:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and "\n" in node.value:
                    found.add(node.value)
    return sorted(found)


TEXTS = _texts()
EXTRA = [params.ParamDoc("zz", "int", ("Z.",)), params.ParamDoc("yy", "", ("Y.", "More."))]


def _check(name: str, text: str, live: object, legacy: object) -> None:
    if live != legacy and text.strip().splitlines()[0] not in CHANGED.get(name, set()):
        pytest.fail(f"{name} differs on:\n{text}\nlive:   {live!r}\nlegacy: {legacy!r}")


def test_the_repository_has_enough_docstrings():
    assert len(TEXTS) > 1000


def test_types_match_the_legacy_parsers():
    for text in TEXTS:
        live, legacy = parse_docstring_types(text), _legacy.parse_docstring_types(text)
        _check("types", text, (live.params, live.returns), (legacy.params, legacy.returns))


def test_param_entries_and_style_match_the_legacy_scanner():
    for text in TEXTS:
        live = params.param_docs(text)
        legacy = legacy_params.param_docs(text)
        _check("entries", text, live and {k: tuple(vars(v).values()) for k, v in live.items()},
               legacy and {k: tuple(vars(v).values()) for k, v in legacy.items()})
        _check("style", text, params.detect_style(text), legacy_params.detect_style(text))


@pytest.mark.parametrize("fallback", ["numpy", "google", "sphinx"])
def test_added_entries_match_the_legacy_editor(fallback):
    legacy_extra = [legacy_params.ParamDoc(e.name, e.type, e.description) for e in EXTRA]
    for text in TEXTS:
        _check("add", text, params.add_param_docs(text, EXTRA, fallback),
               legacy_params.add_param_docs(text, legacy_extra, fallback))
        _check("reference", text, params.add_param_docs(text, [], fallback, reference=["a.f", "B"]),
               legacy_params.add_param_docs(text, [], fallback, reference=["a.f", "B"]))
