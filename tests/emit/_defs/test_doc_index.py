from types import SimpleNamespace

from stubpy.emit._defs import _doc_index
from stubpy.emit._defs._doc_index import DocIndex


class Base:
    def draw(self, width=1):
        """Parameters
        ----------
        width : int
            Base width.
        color : str
            Base color.
        """


class Mid(Base):
    def draw(self, **kwargs):
        """Parameters
        ----------
        width : float
            Mid width.
        """


class Leaf(Mid):
    def draw(self, **kwargs): ...


class Shape:
    """Parameters
    ----------
    size : int
        The size.
    """

    def __init__(self, size=1): ...


def test_runtime_sources_follow_the_mro_nearest_first():
    found = DocIndex().sources(SimpleNamespace(owner=Base.draw), Leaf, "draw")
    assert [label for label, _ in found] == ["Mid.draw", "Base.draw"]
    width = DocIndex().find(SimpleNamespace(owner=Base.draw), "width", Leaf, "draw")
    assert width.label == "Mid.draw" and width.entry.description == ("Mid width.",)
    color = DocIndex().find(SimpleNamespace(owner=Base.draw), "color", Leaf, "draw", types=True)
    assert (color.label, color.type) == ("Base.draw", "str")


def test_static_sources_come_from_source_hints():
    hints = SimpleNamespace(docs=[("pkg.f", "Parameters\n----------\nx : int\n    X.")], owner=Base.draw)
    found = DocIndex().find(hints, "x")
    assert found.label == "pkg.f" and found.entry.type == "int"
    assert DocIndex().find(hints, "width") is None


def test_init_falls_back_to_the_class_docstring():
    found = DocIndex().find(SimpleNamespace(owner=Shape.__init__), "size")
    assert found.label == "Shape" and found.entry.description == ("The size.",)


def test_each_distinct_text_is_parsed_once(monkeypatch):
    calls = []
    real = _doc_index.parse_docstring_types
    monkeypatch.setattr(_doc_index, "parse_docstring_types", lambda doc: calls.append(doc) or real(doc))
    index = DocIndex()
    for _ in range(3):
        index.find(SimpleNamespace(owner=Base.draw), "color", Leaf, "draw", types=True)
    assert len(calls) == 2
