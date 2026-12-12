"""Annotation text reaches a stub only through ``stubpy.emit.typetext`` and its sanctioned entry points.

Every module that formats or binds type text itself (calls :func:`style_text`, :func:`restyle`,
:func:`bind_own_imports` or :meth:`Binder.record_written`) must be in ``_ALLOWED`` with its reason. A new caller fails
here: route it through ``render_type`` (``signature_text``, ``member_text``, ``documented_type``, ``written_type``).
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
    "core/_stubtext/body.py": "names of the TypeVar declarations the stub writes itself",
    "emit/_defs/layout.py": "names of the def line layout writes (overload, receiver types already rendered)",
    "emit/_defs/forwarded.py": "the typing name 'overload' the variants are decorated with",
    "emit/_defs/branch_overloads.py": "a return already rendered by signature_text, re-bound for its branch",
    "emit/aliases.py": "'TypeAlias' and declaration values (TypeVar / NewType calls) the stub writes",
    "emit/special/typeddict.py": "typing names (TypedDict, qualifiers, Any) stubpy writes itself",
    "emit/special/namedtuple.py": "typing names (NamedTuple, Any) stubpy writes itself",
    "emit/_members/ast_attributes.py": "'ClassVar' and types inferred from literal values (builtins only)",
    "emit/classes.py": "class keywords, typing bases (TypedDict, NamedTuple) and 'ClassVar' stubpy writes",
    "emit/functions.py": "decorators kept from source, and a return already rendered by signature_text",
    "emit/methods.py": "decorators ('abstractmethod', 'cached_property', source ones) and rendered returns",
    "emit/ast_only.py": "decorators, receivers and returns of the source-only path, already rendered",
    "emit/overloads.py": "@overload lines copied from source, bound line by line",
    "emit/variables.py": "values of implicit aliases and rebound names, and inferred builtin types",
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
