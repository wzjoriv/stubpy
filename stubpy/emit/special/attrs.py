"""
Live ``attrs`` classes: one annotation line per field the class body leaves untyped.
"""
from __future__ import annotations

from typing import Any

from stubpy._names import hidden
from stubpy.emit.annotations.source import member_text, written_annotation
from stubpy.emit.typetext import MemberKind, written_type
from stubpy.state.context import StubContext


def attrs_field_lines(cls: type, declared: set[str], ctx: StubContext, indent: str = "    ",
                      info: Any = None) -> list[str]:
    """Return ``name: Type`` for the ``attrs`` fields of *cls* not in *declared*; ``Any`` when untyped.

    *info*, the AST metadata of *cls*, gives the source text of a field it annotates.
    """
    lines: list[str] = []
    for field in getattr(cls, "__attrs_attrs__", ()):
        name = field.name
        if name in declared or hidden(name, ctx.config):
            continue
        text = member_text(MemberKind.FIELD, cls, written_annotation(info, name), field.type, ctx) \
            if field.type is not None else ""
        lines.append(f"{indent}{name}: {text or written_type(MemberKind.FIELD, 'Any', ctx)}")
    return lines
