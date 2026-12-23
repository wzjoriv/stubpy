"""Tests for stubpy.analysis.docstrings.params: parameter entries read and written in each style."""
from __future__ import annotations

import pytest

from stubpy.analysis.docstrings.params import (
    REFERENCE_NOTE,
    ParamDoc,
    add_param_docs,
    detect_style,
    param_docs,
    with_added_entries,
)

NUMPY = """Draw a shape.

Parameters
----------
x : int
    Left edge.
**kwargs
    Passed on.

Returns
-------
None
"""

GOOGLE = """Draw a shape.

Args:
    x (int): Left edge.
    **kwargs: Passed on.

Returns:
    None
"""

SPHINX = """Draw a shape.

:param x: Left edge.
:type x: int
:param kwargs: Passed on.
:returns: None
"""

COLOR = ParamDoc("color", "str", ("Fill colour,", "as a name."))
WIDTH = ParamDoc("width", "", ("Stroke width.",))


@pytest.mark.parametrize(("doc", "style"), [
    (NUMPY, "numpy"), (GOOGLE, "google"), (SPHINX, "sphinx"), ("Summary.", "plain"), (None, "plain"),
    ("Summary.\n\n@param x: The x.", None), (GOOGLE + "\n:param y: Y.", None),
])
def test_detect_style(doc, style):
    assert detect_style(doc) == style


@pytest.mark.parametrize("doc", [NUMPY, GOOGLE, SPHINX])
def test_parse_each_style_to_the_same_entries(doc):
    found = param_docs(doc)
    assert found["x"] == ParamDoc("x", "int", ("Left edge.",))
    assert found["kwargs"].description == ("Passed on.",)


def test_parse_multiline_descriptions_and_shared_numpy_entries():
    doc = "Parameters\n----------\na, b : float\n    First line.\n\n    Second paragraph.\n"
    assert param_docs(doc)["b"] == ParamDoc("b", "float", ("First line.", "", "Second paragraph."))
    google = "Draw.\n\nArgs:\n    a (float): First line\n        continued."
    assert param_docs(google)["a"].description == ("First line", "continued.")


@pytest.mark.parametrize("doc", [
    "Draw.\n\nArgs:\n    x (int): X.\n  y: Shallower than the first entry.",
    "Args:\n    x (int): The first line is a title, so cleaning dedents the entries.",
    "Parameters\n----------\nnot an entry line!\n",
    GOOGLE + "\n:param y: Y.",
])
def test_unclear_docstrings_are_never_edited(doc):
    assert param_docs(doc) is None
    assert add_param_docs(doc, [COLOR]) is None


def test_numpy_target_gets_entries_before_its_kwargs_entry():
    out = add_param_docs(NUMPY, [COLOR, WIDTH])
    assert "x : int\n    Left edge.\ncolor : str\n    Fill colour,\n    as a name.\nwidth\n    Stroke width.\n**kwargs" in out
    assert out.endswith("Returns\n-------\nNone")


def test_google_target_keeps_its_indent_and_kwargs_entry():
    doc = "Draw.\n\nArgs:\n  x (int): Left edge.\n  **kwargs: Passed on."
    out = add_param_docs(doc, [COLOR, WIDTH])
    assert out == ("Draw.\n\nArgs:\n  x (int): Left edge.\n  color (str): Fill colour,\n      as a name.\n"
                   "  width: Stroke width.\n  **kwargs: Passed on.")


def test_sphinx_target_gets_param_and_type_fields():
    out = add_param_docs(SPHINX, [COLOR])
    assert ":param kwargs: Passed on.\n:param color: Fill colour,\n    as a name.\n:type color: str\n:returns:" in out
    starred = add_param_docs(":param x: X.\n:param **kwargs: Passed on.", [WIDTH])
    assert starred == ":param x: X.\n:param width: Stroke width.\n:param **kwargs: Passed on."


def test_documented_parameters_are_not_overwritten():
    assert add_param_docs(NUMPY, [ParamDoc("x", "float", ("Other.",))]) is None


@pytest.mark.parametrize(("fallback", "expected"), [
    ("numpy", "Draw.\n\nParameters\n----------\nwidth\n    Stroke width."),
    ("google", "Draw.\n\nArgs:\n    width: Stroke width."),
    ("sphinx", "Draw.\n\n:param width: Stroke width."),
])
def test_docstring_without_a_section_takes_the_fallback_style(fallback, expected):
    assert add_param_docs("Draw.", [WIDTH], fallback) == expected


def test_new_section_goes_before_later_sections_and_doctests():
    assert add_param_docs("Draw.\n\nReturns\n-------\nint", [WIDTH]).startswith(
        "Draw.\n\nParameters\n----------\nwidth\n    Stroke width.\n\nReturns")
    assert add_param_docs("Draw.\n\n>>> draw()", [WIDTH], "google") == "Draw.\n\nArgs:\n    width: Stroke width.\n\n>>> draw()"
    doctest = add_param_docs("Draw.\n\n>>> draw()", [WIDTH])
    assert param_docs(doctest) == {"width": WIDTH} and with_added_entries("Draw.\n\n>>> draw()", doctest) == doctest
    assert add_param_docs(None, [WIDTH]) == "Parameters\n----------\nwidth\n    Stroke width."


def test_cross_style_numpy_source_into_google_target():
    source = param_docs("Parameters\n----------\ncolor : str\n    Fill colour,\n    as a name.")
    out = add_param_docs("Draw.\n\nArgs:\n    x (int): Left edge.", list(source.values()))
    assert out.endswith("    x (int): Left edge.\n    color (str): Fill colour,\n        as a name.")


@pytest.mark.parametrize(("doc", "expected"), [
    (NUMPY, f"Parameters\n----------\nx : int\n    Left edge.\n**kwargs\n    Passed on.\n\nReturns\n-------\nNone\n\n"
            f"See Also\n--------\nBase.draw : {REFERENCE_NOTE}"),
    ("Draw.\n\nArgs:\n    x: X.\n\nExamples:\n    >>> draw()",
     f"Args:\n    x: X.\n\nSee Also:\n    Base.draw: {REFERENCE_NOTE}\n\nExamples:"),
    (SPHINX, f":returns: None\n\n.. seealso:: Base.draw: {REFERENCE_NOTE}"),
])
def test_reference_instead_of_entries(doc, expected):
    assert expected in add_param_docs(doc, [], reference=["Base.draw"])


def test_reference_joins_an_existing_see_also_section():
    doc = "Draw.\n\nSee Also\n--------\nfill : Fills.\n\nExamples\n--------\n>>> draw()"
    out = add_param_docs(doc, [], reference=["Base.draw"])
    assert f"fill : Fills.\nBase.draw : {REFERENCE_NOTE}\n\nExamples" in out


@pytest.mark.parametrize("doc", [NUMPY, GOOGLE, SPHINX, "Draw."])
def test_with_added_entries_restores_what_stubpy_added(doc):
    stub = add_param_docs(doc, [COLOR, WIDTH])
    assert with_added_entries(doc, stub) == stub
    ref = add_param_docs(doc, [], reference=["Base.draw"])
    assert with_added_entries(doc, ref) == ref
    assert with_added_entries(doc, doc) == doc


def test_numpy_keyword_arguments_sections_document_parameters():
    doc = "Draw.\n\nKeyword Arguments\n-----------------\ncolor : str\n    Fill."
    assert param_docs(doc) == {"color": ParamDoc("color", "str", ("Fill.",))}
    assert add_param_docs(doc, [ParamDoc("color", "int", ("Other.",))]) is None
