"""
Tests for carrying forwarded parameter descriptions into a stub docstring.
"""
import inspect

from stubpy.emit._defs import forwarded_docs
from stubpy.emit._defs.forwarded_docs import forwarded_docstring
from stubpy.resolve.static._raw import SourceHints
from stubpy.state.context import StubContext

SOURCE = '''Draw a shape.

Parameters
----------
width : int
    The width.
color
    The fill.
'''

OWN = '''Draw a box.

Parameters
----------
name : str
    The label.
'''


def _param(name):
    return inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY), SourceHints(docs=(("shape", SOURCE),))


def test_untyped_entries_never_parse_the_annotations(monkeypatch):
    calls = []
    monkeypatch.setattr(forwarded_docs, "_annotations", lambda strs: calls.append(strs) or {})
    doc = forwarded_docstring(OWN, [_param("color")], {"name"}, ["color: str = ..."], StubContext())
    assert doc is not None and "The fill." in doc
    assert calls == []


def test_a_typed_entry_keeps_its_type_only_when_the_annotation_matches():
    match = forwarded_docstring(OWN, [_param("width")], {"name"}, ["width: int = ..."], StubContext())
    other = forwarded_docstring(OWN, [_param("width")], {"name"}, ["width: str = ..."], StubContext())
    assert match is not None and "width : int" in match
    assert other is not None and "width : int" not in other and "The width." in other
