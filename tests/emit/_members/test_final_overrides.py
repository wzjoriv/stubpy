"""A ``Final`` class attribute an override makes invalid is declared with its plain type, with a warning."""
from __future__ import annotations

import pytest

from tests.conftest import make_stub_ctx

SOURCE = """
    from typing import ClassVar, Final

    class Node:
        tagname: str
        model: ClassVar[tuple[str, ...]] = ()

    class Element(Node):
        tagname: Final = "element"
        model: Final = ("body",)
        valid: Final = ("ids",) + ("source",)
        count: Final[int] = 1
        kept: Final = "kept"

    class Paragraph(Element):
        valid: Final = Element.valid + ("align",)
        count = 2
"""


def _warned(ctx) -> set[str]:
    return {d.symbol.rpartition(".")[2] for d in ctx.diagnostics.warnings if "Final dropped" in d.message}


@pytest.mark.parametrize("imports", ["all", "none"])
def test_overridden_final_is_dropped_with_a_warning(imports):
    stub, ctx = make_stub_ctx(SOURCE, imports=imports)
    element = stub.split("class Element(", 1)[1].split("class Paragraph(", 1)[0]
    assert "tagname: str\n" in element
    assert "model: ClassVar[tuple[str, ...]]\n" in element
    assert "valid: tuple[str, ...]\n" in element
    assert "count: int\n" in element
    assert 'kept: Final = "kept"' in element
    assert "valid: tuple[str, ...]" in stub.split("class Paragraph(", 1)[1]
    assert _warned(ctx) == {"tagname", "model", "valid", "count"}
    assert all('overridden_final = "keep"' in d.message for d in ctx.diagnostics.warnings if "Final" in d.message)


@pytest.mark.parametrize("imports", ["all", "none"])
def test_overridden_final_keep_keeps_the_authors_final(imports):
    stub, ctx = make_stub_ctx(SOURCE, imports=imports, overridden_final="keep")
    assert 'tagname: Final = "element"' in stub and "count: Final[int]" in stub
    assert not _warned(ctx)


def test_mixin_final_beside_another_base_is_dropped():
    stub, ctx = make_stub_ctx("""
        from typing import Final

        class Element:
            names: Final = ("ids",)

        class Labeled:
            names: Final = ("ids", "backrefs")

        class Message(Labeled, Element):
            pass
    """, imports="none")
    assert stub.count("names: tuple[str, ...]") == 2
    assert any("another base of mod.Message" in d.message for d in ctx.diagnostics.warnings)


def test_final_type():
    from stubpy.emit._members.final_overrides import final_type

    assert (final_type("typing.Final"), final_type("Final[ClassVar]"), final_type("ClassVar[int]")) == ("", "ClassVar", None)
