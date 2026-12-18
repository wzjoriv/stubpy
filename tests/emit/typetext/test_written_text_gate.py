"""Annotation text reaches a stub only through ``stubpy.emit.typetext`` and its sanctioned entry points.

Every module that formats or binds type text itself (calls :func:`style_text`, :func:`restyle`,
:func:`bind_own_imports` or :meth:`Binder.record_written`) must be in ``_ALLOWED`` with its reason. A new caller fails
here: route it through ``render_type`` (``signature_text``, ``member_text``, ``documented_type``, ``written_type``),
or, for text stubpy writes itself, ``bind_written_name`` / ``bind_written_names`` / ``rebind``.
"""
from __future__ import annotations

import ast
from pathlib import Path

import stubpy

_PACKAGE = Path(stubpy.__file__).parent
_WRITERS = frozenset({"style_text", "restyle", "bind_own_imports", "record_written"})
_SANCTIONED = "emit/typetext/"

_ALLOWED = {
    "emit/annotations/style.py": "defines style_text / restyle: pure formatting, called inside render_type",
    "emit/annotations/source.py": "aliased_type_text, render_type's source step, restyles the text it checks",
    "emit/annotations/handlers.py": "runtime handlers: render_type's runtime step, which checks the result",
    "emit/aliases.py": "an assignment alias value copied from source, not a type render_type decides",
    "emit/variables.py": "implicit alias values and rebound function targets copied from source",
}


def _writers(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if name in _WRITERS:
                found.append(f"{name}@{node.lineno}")
    return found


def _callers() -> dict[str, list[str]]:
    found = {}
    for path in sorted(_PACKAGE.rglob("*.py")):
        rel = path.relative_to(_PACKAGE).as_posix()
        if not rel.startswith(_SANCTIONED) and (calls := _writers(path)):
            found[rel] = calls
    return found


def test_only_allowed_modules_write_annotation_text_directly():
    unlisted = {rel: calls for rel, calls in _callers().items() if rel not in _ALLOWED}
    assert not unlisted, f"route these through render_type (or allow them with a reason): {unlisted}"


def test_the_allowlist_has_no_stale_entries():
    assert not sorted(set(_ALLOWED) - set(_callers()))


def test_style_text_only_formats():
    from stubpy.emit.annotations.style import style_text
    from stubpy.state.context import StubContext

    ctx = StubContext()
    assert style_text("Optional[Gone]", ctx) == "Gone | None"
    assert ctx.extra_imports == {}
