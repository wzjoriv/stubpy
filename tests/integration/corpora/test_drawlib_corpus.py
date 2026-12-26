"""The drawlib corpus (``corpora/drawlib``): every module stubs cleanly, with and without importing it."""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import stubpy
from stubpy import Config, Level
from tests.conftest import one_line

CORPUS = Path(__file__).resolve().parents[3] / "corpora" / "drawlib" / "drawlib"
PEP695_MODULE = "_aliases312"

pytestmark = pytest.mark.skipif(not CORPUS.is_dir(), reason="drawlib corpus not present")


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    """Generate the corpus once; return ``(report, stub root)``."""
    out = tmp_path_factory.mktemp("drawlib")
    report = stubpy.generate(str(CORPUS), str(out), config=Config())
    return report, out / "drawlib"


@pytest.fixture(scope="module")
def source_only(tmp_path_factory):
    """Generate the corpus without importing it; return ``(report, stub root)``."""
    out = tmp_path_factory.mktemp("drawlib_no_import")
    report = stubpy.generate(str(CORPUS), str(out), config=Config(imports="none"))
    return report, out / "drawlib"


def _stub(root: Path, rel: str) -> str:
    return (root / rel).read_text(encoding="utf-8")


def _section(text: str, start: str) -> str:
    """Return the block of *text* from the line starting with *start* to the next top-level statement."""
    body = text.split(start, 1)[1]
    return start + re.split(r"\n(?=\S)", body, maxsplit=1)[0]


def _assert_clean(report) -> None:
    failed = {Path(r.source).stem for r in report.failed}
    assert failed == set()
    for result in report.results:
        errors = [d for d in result.diagnostics if d.level is Level.ERROR]
        assert not errors, (result.source, errors)
        if Path(result.source).stem == PEP695_MODULE and sys.version_info < (3, 12):
            assert not result.text and any("needs Python 3.12" in d.message for d in result.warnings)


def _assert_parses(root: Path) -> None:
    stubs = list(root.rglob("*.pyi"))
    assert len(stubs) >= 35
    for path in stubs:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_no_failures_and_no_error_diagnostics(corpus):
    _assert_clean(corpus[0])


def test_every_stub_parses(corpus):
    _assert_parses(corpus[1])


def test_source_only_is_clean_and_parses(source_only):
    report, root = source_only
    _assert_clean(report)
    _assert_parses(root)
    assert "size: LengthLike," in _section(_stub(root, "elements/shapes/_basic.pyi"), "class Rect(")


def test_no_name_is_bound_twice(corpus):
    _, root = corpus
    for path in root.rglob("*.pyi"):
        bound: list[str] = []
        packages: set[str] = set()  # ``import a.b`` and ``import a.c`` bind the same ``a``
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.asname is None and "." in a.name:
                        root = a.name.split(".")[0]
                        if root in packages:
                            continue
                        packages.add(root)
                    bound.append((a.asname or a.name).split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                bound += [a.asname or a.name for a in node.names if a.name != "*"]
            elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in bound:
                    bound.append(node.name)
        dupes = {n for n in bound if bound.count(n) > 1}
        assert not dupes, (path, dupes)


def test_one_import_line_per_module(corpus):
    _, root = corpus
    for path in root.rglob("*.pyi"):
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()  # names under a ``# type: ignore`` keep a statement of their own
        modules = [(n.level, n.module, "type: ignore" in lines[n.lineno - 1]) for n in ast.parse(text).body
                   if isinstance(n, ast.ImportFrom) and n.names[0].name != "*"]
        assert len(modules) == len(set(modules)), path


def test_aliases_are_kept_with_their_import(corpus):
    _, root = corpus
    shapes = _stub(root, "elements/shapes/_basic.pyi")
    assert re.search(r"^from \.\.\.attributes\.length import (.*, )?LengthLike\b", shapes, re.M)
    assert "x: LengthLike = 0," in _section(shapes, "class Rect(")
    assert "Length | float | int | str" not in shapes


def test_rect_kwargs_chain(corpus):
    _, root = corpus
    rect = _section(_stub(root, "elements/shapes/_basic.pyi"), "class Rect(")
    init = rect.split("def square")[0]
    assert "stroke_width: LengthLike | None = None," in init
    assert "fill: PaintValue = None," in init
    assert "from ...color import PaintValue" in _stub(root, "elements/shapes/_basic.pyi")


def test_rect_square_resolves_through_cls_call(corpus):
    _, root = corpus
    square = _section(_stub(root, "elements/shapes/_basic.pyi"), "class Rect(").split("def square(")[1].split("def ")[0]
    assert "size: LengthLike," in square
    assert "fill: PaintValue = None," in square and "rx: LengthLike | None = None," in square


def test_package_init_reexports_star_imported_names(corpus):
    _, root = corpus
    init = _stub(root, "__init__.pyi")
    tree = ast.parse(init)
    assert not any(isinstance(n, ast.ImportFrom) and n.names[0].name == "*" for n in tree.body)
    for name in ("Rect", "FeGaussianBlur", "LinearGradient", "Animate"):
        assert f"{name} as {name}," in init
    exported = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "__all__")
    names = ast.literal_eval(exported.value)
    assert {"Rect", "FeGaussianBlur", "write_async", "Document"} <= set(names)


def test_names_hidden_by_all_are_emitted_when_referenced(corpus):
    _, root = corpus
    base = _stub(root, "elements/base.pyi")
    assert 'E = TypeVar("E", bound=Element)' in base
    assert "def copy(self: E) -> E: ..." in base
    assert "class _XYCommand(PathCommand):" in _stub(root, "path/commands.pyi")


def test_stub_meaningful_decorators_are_kept(corpus):
    _, root = corpus
    document = _stub(root, "document.pyi")
    assert re.search(r"@classmethod\n    @contextmanager\n    def writing\(", document)
    assert "@contextmanager\n    def nest(" in document
    assert "@singledispatch\ndef format_value(" in _stub(root, "attributes/values.pyi")
    assert "@cached_property\n    def hsl(self)" in _stub(root, "color.pyi")


def test_descriptor_protocol_and_init_subclass(corpus):
    _, root = corpus
    attr = _stub(root, "attributes/descriptors.pyi")
    for method in ("__set_name__", "__set__", "__delete__"):
        assert f"def {method}(self" in attr
    assert attr.count("def __get__(") == 2
    assert "def __init_subclass__(\n        cls,\n        *,\n        tag: str | None = None," in _stub(
        root, "elements/base.pyi")


def test_async_generator_is_a_plain_def(corpus):
    _, root = corpus
    text = _stub(root, "io/_async.pyi")
    assert "async def write_async(" in text
    assert "async def aiter_chunks" not in text and "def aiter_chunks(" in text
    assert "-> AsyncIterator[str]:" in text


def test_type_checking_branch_wins(corpus):
    _, root = corpus
    typing_stub = _stub(root, "_internal/_typing.pyi")
    assert "from typing_extensions import (\n    NotRequired as NotRequired,\n    Required as Required,\n    Self as Self,\n)" in typing_stub
    assert "Self = TypeVar" not in typing_stub
    shapes = _stub(root, "elements/shapes/_basic.pyi")
    assert re.search(r"^from \.\.\._internal\._typing import .*\bSelf\b", shapes, re.M)
    assert not re.search(r"^from typing import .*\bSelf\b", shapes, re.M)


def test_partial_module_attributes(corpus):
    _, root = corpus
    length = _stub(root, "attributes/length.pyi")
    assert "def px(value: float, *, unit: Unit = Unit.PX) -> Length: ..." in one_line(length)


def test_dataclass_initvar_and_protocol(corpus):
    _, root = corpus
    writer = _stub(root, "io/writer.pyi")
    assert "@dataclass(kw_only=True)" in writer
    assert "pretty: InitVar[bool]" in writer
    assert "pretty: InitVar[bool] = True" in writer
    assert "pretty: bool = True," in _section(writer, "class Writer:")
    assert "def __init__" not in _stub(root, "attributes/protocols.pyi")


def test_enum_aliases_and_flags(corpus):
    _, root = corpus
    categories = _stub(root, "elements/_categories.pyi")
    assert "GROUPING = CONTAINER" in categories
    assert re.search(r"class ContentModel\((enum\.)?Flag\):", categories)
    assert "USER = NONE" in _stub(root, "attributes/length.pyi")


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 syntax needs Python 3.12+")
def test_pep695_generics(corpus):
    _, root = corpus
    text = _stub(root, f"_internal/{PEP695_MODULE}.pyi")
    assert "type Pair[T] = tuple[T, T]" in text
    assert "class Stack[T]:" in text
    assert "def first[T](items: Iterable[T], default: T) -> T: ..." in text


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 syntax needs Python 3.12+")
def test_pep695_alias_naming_a_type_checking_import(corpus):
    report, root = corpus
    text = _stub(root, f"_internal/{PEP695_MODULE}.pyi")
    assert "Index: TypeAlias = dict[str, ElementId]" in text
    assert "from ._typing import ElementId" in text
    assert not [d for r in report.results for d in r.diagnostics if "emission failed" in d.message]


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 syntax needs Python 3.12+")
def test_pep695_parameters_bind_where_they_are_declared(corpus, source_only):
    for _, root in (corpus, source_only):
        text = _stub(root, f"_internal/{PEP695_MODULE}.pyi")
        assert "type Table[K] = dict[K, list[K]]" in text
        assert "class Slot[V]:\n    value: V\n\n    def __init__(self, value: V) -> None: ...\n    def get(self) -> V: ..." in text
        assert "def zipped[A, B](keys: list[A], values: list[B]) -> dict[A, B]: ..." in text
        assert "Incomplete" not in text


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 syntax needs Python 3.12+")
def test_pep695_in_a_version_branch_is_lowered_with_its_typevar_import(corpus):
    text = _stub(corpus[1], f"_internal/{PEP695_MODULE}.pyi")
    assert '    T = TypeVar("T")\n\n    def last(items: list[T]) -> T: ...' in text
    assert "from typing import TypeAlias, TypeVar" in text and "Incomplete" not in text


def _method(text: str, name: str) -> str:
    """The stub lines of method *name*, every overload included."""
    out: list[str] = []
    keep = False
    for line in text.splitlines():
        if line.startswith(f"    def {name}("):
            keep = True
        elif line.startswith(("    def ", "    @", "class ", "def ")) and not (out and out[-1] == "    @overload"):
            keep = False
        elif line and not line.startswith(" "):
            keep = False
        if keep:
            out.append(line)
    assert out, name
    return "\n".join(out)


def test_factory_shortcuts_expand_the_class_they_construct(corpus):
    _, root = corpus
    factory = _stub(root, "elements/_factory.pyi")
    assert "from .shapes import Circle, Line, Path, Rect" in factory
    circle = _method(factory, "circle")
    assert circle.rstrip().endswith("-> Circle: ...")
    assert "def circle(\n        self,\n        cx: LengthLike = 0,\n        cy: LengthLike = 0,\n        r: LengthLike = 0,\n        *,\n" in factory
    assert "*args" not in circle
    rect = _method(factory, "rect")
    assert "x: LengthLike = 0," in rect and "fill: PaintValue = None," in rect and "rx: LengthLike | None = None," in rect
    assert "*args" not in rect
    for name in ("group", "linear_gradient"):
        assert "*args: Child," in _method(factory, name)


def test_shortcuts_are_inherited_by_document_and_containers(corpus):
    _, root = corpus
    assert "class Document(ElementFactory):" in _stub(root, "document.pyi")
    assert "class GraphicsContainer(\n    ElementFactory,\n" in _stub(root, "elements/container.pyi")


def test_lowercase_aliases_are_reexported(corpus):
    _, root = corpus
    aliases = _stub(root, "aliases.pyi")
    assert "circle: TypeAlias = Circle" in aliases and "linear_gradient: TypeAlias = LinearGradient" in aliases
    assert "from .elements import" in aliases
    init = _stub(root, "__init__.pyi")
    tree = ast.parse(init)
    star = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.names[0].name == "*"]
    assert not star
    imported = {a.asname for n in tree.body if isinstance(n, ast.ImportFrom) and n.module == "aliases" for a in n.names}
    assert {"circle", "rect", "linear_gradient", "fe_gaussian_blur", "svg", "path"} <= imported
    assert {"filter", "set"} <= imported
    exported = ast.literal_eval(next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "__all__").value)
    assert {"circle", "fe_gaussian_blur", "Circle"} <= set(exported)
    assert not {"filter", "set"} & set(exported)


def test_operator_dunders_and_their_overloads(corpus):
    _, root = corpus
    compose = _stub(root, "elements/_compose.pyi")
    assert "def __add__(self: Element, other: Element | Iterable[Element]) -> Group: ..." in compose
    assert "def __radd__(self: Element, other: Iterable[Element]) -> Group: ..." in compose
    path = _stub(root, "elements/shapes/_path.pyi")
    add = _section(path, "class Path(").split("    @overload\n    def __add__", 1)[1]
    assert add.startswith("(self, other: Path | PathData | str) -> Path: ...")
    assert "@overload\n    def __add__(self, other: Element | Iterable[Element]) -> Group: ..." in path
    assert path.count("def __add__(") == 2
    assert "def __iadd__(self, other: Path | PathData | str) -> Self: ..." in path
    document = _stub(root, "document.pyi")
    container = _stub(root, "elements/container.pyi")
    for line in ("def __mod__(self, element: Element) -> FuncIRI: ...",
                 "def __imod__(self, elements: Element | Iterable[Element]) -> Self: ..."):
        assert line in document and line in container
    assert "def __iadd__(self, elements: Element | Iterable[Element]) -> Self: ..." in document
    assert "def __iadd__(self, children: ChildT | Iterable[ChildT]) -> Self: ..." in container
    geometry = _stub(root, "elements/_geometry.pyi")
    for dunder in ("or", "and", "sub", "xor"):
        assert f"def __{dunder}__(self, other: Operand) -> Path: ..." in geometry
        assert f"def __r{dunder}__(self, other: Operand) -> Path: ..." in geometry
        assert f"def __i{dunder}__(self, other: Operand) -> Self: ..." in path
    assert "def __matmul__(self, transform: TransformLike) -> Path: ..." in geometry
    assert "def __rmatmul__(self, transform: TransformLike) -> Path: ..." in geometry
    assert "def __imatmul__(self, transform: TransformLike) -> Self: ..." in path
    transform = _stub(root, "transform.pyi")
    assert "@overload\n    def __matmul__(self, other: Matrix) -> Matrix: ...\n    @overload\n    def __matmul__(self, other: Point | tuple[float, float]) -> Point: ..." in transform
    assert transform.count("@overload\n    def __matmul__(") == 4
    assert "def __radd__(self, other: PathData | str | int) -> PathData: ..." in _stub(root, "path/data.pyi")


def test_optional_skia_import_leaks_no_fallback(corpus):
    _, root = corpus
    skia = _stub(root, "ops/_skia.pyi")
    assert "class MissingDependencyError(ImportError):" in skia
    assert "def available() -> bool: ..." in skia
    assert "def require_skia(feature: str) -> Any: ..." in skia
    assert "INSTALL_HINT: Final" in skia
    assert "Geometry: TypeAlias = PathOperand | PathData | str" in skia
    assert "def _load" not in skia
    for path in root.rglob("*.pyi"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(import skia|from skia\b)", text, re.M), path
        assert "importlib" not in text and "= None  #" not in text, path
        assert not re.search(r"^skia\b", text, re.M), path
    ops = _stub(root, "ops/__init__.pyi")
    assert "MissingDependencyError as MissingDependencyError" in ops and "available as available" in ops


def test_typed_dict_fields_and_totality(corpus):
    _, root = corpus
    writer = _stub(root, "io/writer.pyi")
    assert "class SerializeSettings(TypedDict, total=False):" in writer
    assert "    indent: Required[str]\n    precision: int\n    xml_declaration: bool\n    encoding: NotRequired[str]" in writer


def test_subpackage_layout_is_mirrored(corpus):
    _, root = corpus
    for rel in ("elements/shapes/__init__.pyi", "elements/shapes/_basic.pyi", "elements/effects.pyi", "cli.pyi",
                "ops/__init__.pyi", "io/_async.pyi", "path/commands.pyi"):
        assert (root / rel).is_file(), rel
    shapes = _stub(root, "elements/shapes/__init__.pyi")
    assert "from ._basic import Circle as Circle, Line as Line, Rect as Rect, Shape as Shape" in shapes
    assert "def main(argv: Sequence[str] | None = None) -> int: ..." in _stub(root, "cli.pyi")


def test_registry_dispatch_overloads_per_literal_key(corpus):
    _, root = corpus
    registry = _stub(root, "elements/shapes/_registry.pyi")
    assert "REGISTRY: dict[str, type[Shape]]" in registry
    assert registry.count("@overload\ndef make_shape(") == 4
    assert '    kind: Literal["circle"],\n    *,\n    cx: LengthLike = 0,' in registry
    assert '    kind: Literal["line"],\n    *,\n    x1: LengthLike = 0,' in registry
    assert ") -> Rect: ..." in registry
    assert 'def make_shape(kind: Literal["circle", "rect", "line"], **kwargs: Any) -> Shape: ...' in registry
    assert registry.count("    @overload\n    @classmethod\n    def build(") == 4
    assert '        kind: Literal["rect"],\n' in registry


def test_hash_in_a_string_default_survives_a_multiline_signature(corpus):
    _, root = corpus
    assert ("def tint(\n    element: Rect,\n    *,\n    fill: str = '#c8ccd4',\n"
                    "    stroke: str = '#2b2f36',\n    stroke_width: float = 1.0,\n) -> Rect: ...")
    assert '    fill: str = "#c8ccd4"\n' in _section(_stub(root, "theme.pyi"), "class Style:")


def test_open_keywords_are_expanded(corpus):
    _, root = corpus
    theme = _stub(root, "theme.pyi")
    save = _section(theme, "class Swatch:").split("def save(")[1].split("-> None")[0]
    assert "path: str," in save and "buffering: int = -1," in save and "closefd: bool = True," in save
    assert "**kwargs" not in save
    assert "encoding: str | None = None," in save and "opener: Callable[[str, int], int] | None = None," in save


def test_dataclass_replace_expands_into_fields(corpus):
    _, root = corpus
    variant = _method(_stub(root, "theme.pyi"), "variant")
    assert "fill: str = ..." in variant and "**changes" not in variant


def test_template_variadics_take_the_signature_of_the_method_they_forward_to(corpus):
    _, root = corpus
    render = _method(_stub(root, "theme.pyi"), "render")
    assert "def render(self, name: str, *, scale: float = 1.0) -> str: ..." in one_line(render)
    assert "*args" not in render and "**kwargs" not in render


def test_hidden_and_non_identifier_files_are_excluded_by_default(corpus):
    report, root = corpus
    shapes = CORPUS / "elements" / "shapes"
    assert {(Path(p).name, pattern) for p, pattern in report.excluded} >= {
        (".backup_shapes.py", ".*"), ("shapes-v1.py", "<non-identifier>")}
    assert (shapes / ".backup_shapes.py").is_file() and (shapes / "shapes-v1.py").is_file()
    assert sorted(p.name for p in (root / "elements" / "shapes").iterdir()) == [
        "__init__.pyi", "_basic.pyi", "_path.pyi", "_registry.pyi"]


def test_show_excluded_lists_them(capsys, tmp_path):
    from stubpy.cli import main

    assert main([str(CORPUS), "-o", str(tmp_path / "out"), "--no-config", "--show-excluded"]) == 0
    out = capsys.readouterr().out
    assert ".backup_shapes.py (.*)" in out and "shapes-v1.py (<non-identifier>)" in out


def test_import_blocked_module_falls_back_to_source_with_an_info():
    result = stubpy.render(CORPUS / "theme.py", config=Config(imports="stdlib"))
    assert result.ok
    blocked = [d for d in result.diagnostics if "blocked by stubpy import policy" in d.message]
    assert blocked and all(d.level is Level.INFO for d in blocked)
    assert not any(d.level is Level.ERROR for d in result.diagnostics)
    assert "def tint(" in result.text and 'fill: str = "#c8ccd4",' in result.text
    assert "class Style:" in result.text


def test_runtime_state_that_raises_when_inspected(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        ast.parse(stub)
        assert "settings: _LazySettings" in stub
        assert "def from_tuple(cls: type[NamedTuple], values: tuple[float, ...]) -> type[NamedTuple]: ..." in one_line(stub)
        assert "    value: str" in stub and "return:" not in stub
        assert "id: Any," in one_line(stub) and "class:" not in stub
        assert "SHORT_VERSION: TypeAlias" not in stub
    assert "SHORT_VERSION: str" in _stub(corpus[1], "runtime.pyi")


def test_module_raising_base_exception_at_import():
    result = stubpy.render(CORPUS / "_gpu_backend.py")
    assert result.ok
    assert "def render(scene: object, samples: int = 4) -> bytes: ..." in result.text
    assert any("BackendUnavailable" in d.message and d.level is Level.WARNING for d in result.diagnostics)


def test_shadowed_base_from_the_parent_package_and_functional_typeddict(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "io/plain.pyi")
        ast.parse(stub)
        assert "class Writer(io.Writer):" in stub or "class Writer(writer.Writer):" in stub
        assert 'Capabilities = TypedDict("Capabilities", {"line width": int, "wraps": bool})' in stub


def test_type_checking_classes_reexports_and_unhashable(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        assert "class ExportOptions(TypedDict, total=False):" in stub
        assert "from typing_extensions import Buffer" in stub
        assert "__hash__: ClassVar[None]  # type: ignore[assignment]" in stub
        assert "MutableMapping as MutableMapping" in _stub(root, "compat.pyi")


def test_nested_class_through_self_and_module_values(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        assert "self.Renderer" not in stub
        assert "import json as codec" in stub
        assert "encoder: codec.JSONEncoder | None = None" in stub or "encoder: JSONEncoder | None = None" in stub


def test_class_relabelled_to_a_public_module(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "class DrawError(Exception):" in stub and "class ClipError(DrawError):" in stub
    assert "import DrawError" not in stub


def test_class_of_a_private_module_is_written_through_its_public_package(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "theme.pyi")
        assert re.search(r"^from \. import (.*, )?palette\b", stub, re.M), stub
        assert "-> palette.Spectrum: ..." in stub and "_spectrum" not in stub


def test_forwarded_class_named_like_a_builtin_is_module_qualified_without_importing(source_only):
    """``redraw`` forwards to ``retry(failure: TimeoutError | None)``, that module's own class: imported bare,
    ``TimeoutError`` would mean drawlib's class everywhere in the stub."""
    stub = _stub(source_only[1], "theme.pyi")
    assert "failure: _errors.TimeoutError | None = None" in stub, stub
    assert not re.search(r"^from \S+ import (.*, )?TimeoutError\b", stub, re.M), stub


def test_forwarded_class_shadowed_by_the_module_is_module_qualified(corpus, source_only):
    stub = _stub(corpus[1], "watchdog.pyi")
    assert "failure: exports.TimeoutError | None = None" in stub
    stub = _stub(source_only[1], "watchdog.pyi")
    assert "from . import _errors" in stub and "failure: _errors.TimeoutError | None = None" in stub


def test_forwarded_private_class_of_a_sibling_module(corpus, source_only):
    for _, root in (corpus, source_only):  # imported: the stub of ``_errors`` keeps ``_Budget`` (``pause`` names it)
        stub = _stub(root, "watchdog.pyi")
        assert "from ._errors import _Budget" in stub
        assert "budget: _Budget | None = None" in stub


def test_forwarded_private_class_the_sibling_stub_drops(corpus, source_only):
    for _, root in (corpus, source_only):  # only private ``_wait`` names ``_Slot``: no stub defines it
        assert "_Slot" not in _stub(root, "_errors.pyi")
        assert "_Slot" not in _stub(root, "standby.pyi")


def test_forwarded_alias_the_module_rebinds_is_module_qualified(corpus, source_only):
    for _, root in (corpus, source_only):  # ``standby`` defines its own ``Seconds``: the forwarded one is qualified
        stub = _stub(root, "standby.pyi")
        assert "from . import timing" in stub
        assert "def rest(*, delay: timing.Seconds = 0.0) -> None: ..." in stub


def test_forwarded_star_imported_name_is_imported_by_name(corpus, source_only):
    for _, root in (corpus, source_only):  # ``drowse`` binds ``Seconds`` by ``from .timing import *``
        stub = _stub(root, "snooze.pyi")
        assert "from .timing import Seconds" in stub
        assert "def doze(*, delay: Seconds = 0.0) -> None: ..." in stub


def test_class_in_a_module_of_the_same_name_and_acronym_aliases(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        assert "class Outline(Glyph.Glyph):" in stub
        assert "StrOrURL: TypeAlias = " in stub
    assert "\nPROTOTYPE: Glyph.Glyph\n" in _stub(corpus[1], "runtime.pyi")  # the bare name is the module


def test_untyped_namedtuple_and_bare_final(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        assert 'TagInfo = namedtuple("TagInfo", "value name")' in stub
        assert 'TagSpan = namedtuple("TagSpan", "start, stop")' in stub
        assert 'TagMark = namedtuple("TagMark", "where")' in stub
        assert "    source: Final = ..." in stub


def test_typing_overload_is_qualified_when_the_module_binds_overload_to_something_else(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "typed_rows.pyi")
        assert "@overload\n" not in stub and "from .extending import overload" not in stub
        assert "import typing\n" in stub
        assert stub.count("@typing.overload\n") == 5 and "def rows_len(rows: Rows) -> int: ..." in stub
        assert "    @typing.overload  # type: ignore[override]\n    def pick(self, i: str) -> int: ..." in stub
        assert "functools" not in stub and "from .extending import cached_property" in stub  # the library's own


def test_decorator_made_same_named_class_and_descriptor_dunders(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "class LogNorm(Norm):" in stub
    assert "def __getattr__(self, name: str)" in stub


def test_typing_alias_shadowed_by_a_local_class(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "markup.pyi")
        assert "List[Node]" not in stub.replace("t.List[Node]", "")


def test_defaults_of_library_types_and_classes(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "step: Decimal" not in stub and "encoder: type =" not in stub and "encoder: ABCMeta" not in stub


def test_forwarded_self_and_type_named_parameters(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        model = _section(stub, "class Model")
        assert model.count("self") == 1 and "scale: float = 1.0" in model
        assert "Type=None, type=None" in one_line(stub)


def test_module_that_opens_a_missing_file_at_import():
    result = stubpy.render(CORPUS / "_fixture_data.py")
    assert result.ok and "def load(name: str) -> list[str]: ..." in result.text


def test_class_level_signature(corpus):
    circle = _section(_stub(corpus[1], "runtime.pyi"), "class Circle")
    assert "r: float = 0.0" in circle and "fill: str | None = None" in circle and "*children: Any" in circle


def test_runtime_plain_generic_base_and_private_alias_parts(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "class Query(Rows[int]):" in stub
    assert "RowArgument: TypeAlias = " in stub


def test_names_declared_once(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert _section(stub, "class Policy").count("base_uri") == 1
    assert _section(stub, "class Fit").count("slope") == 1


def test_star_reexport_of_relabelled_classes(corpus):
    stub = _stub(corpus[1], "exports.pyi")
    assert "class " not in stub
    assert "RenderError as RenderError" in stub and "LayoutError as LayoutError" in stub


def test_hostile_runtime_patterns_from_the_battle_rounds(corpus, source_only):
    stub = _stub(corpus[1], "runtime.pyi")
    ast.parse(stub)
    assert "render_later: Deferred" in stub
    charset = _section(stub, "class Charset")
    for line in ("LIMIT: int", "chars: class_cached", "DIGITS: range", "UPPER: range", "PATTERN: Pattern"):
        assert line in charset
    assert "??" not in charset
    assert 'nodes: Rows[_T] | None = None' in stub
    assert "SPAN: int" in stub and "SPAN: int" in _stub(source_only[1], "runtime.pyi")
    assert "native: _NativeLibrary" in stub
    assert "class _NativeLibrary(types.ModuleType): ..." in stub  # its base is named, not inlined per interpreter
    assert "class _NativeLibrary(types.ModuleType): ..." in _stub(source_only[1], "runtime.pyi")


def test_bases_claiming_a_module_that_does_not_hold_them(corpus, source_only):
    stub, source = _stub(corpus[1], "runtime.pyi"), _stub(source_only[1], "runtime.pyi")
    assert "_frozen_importlib" not in stub
    assert "class Counts(NamedTuple):\n    hits: Any\n    misses: Any" in stub
    assert "class Ledger:\n    def close(self)" in stub  # its base is inlined: no stub can name it
    assert "class Ledger(Incomplete): ..." in source


def test_disabled_hash_is_declared_once_with_its_ignore(corpus, source_only):
    for root in (corpus[1], source_only[1]):
        swatch = _section(_stub(root, "runtime.pyi"), "class Swatch")
        assert swatch.count("__hash__") == 1 and "__hash__: ClassVar[None]  # type: ignore[assignment]" in swatch


def test_star_reexports_survive_every_way_of_building_all(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "palette/__init__.pyi")
        assert "swatch as swatch" in stub and "mix as mix" in stub and "ramp as ramp" in stub
    exported = _stub(corpus[1], "palette/__init__.pyi").split("__all__ = [", 1)[1]
    assert all(f'"{name}"' in exported for name in ("DEFAULT", "swatch", "WHITE", "mix", "ramp", "NORMAL"))
    assert "__all__" not in _stub(source_only[1], "palette/__init__.pyi")


def test_tuple_unpacked_constants_are_declared(corpus, source_only):
    blend = _stub(corpus[1], "palette/blend.pyi")
    assert "NORMAL: Mode" in blend and "MULTIPLY: Mode" in blend
    for _, root in (corpus, source_only):
        stub = _stub(root, "palette/blend.pyi")
        assert "LIGHT: str" in stub and "DARK: str" in stub


def _has_signature(fn) -> bool:
    import inspect

    try:
        inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    return True


@pytest.mark.skipif(_has_signature(max), reason="max has a readable signature on this interpreter")
def test_definitions_swapped_for_unsigned_c_functions_keep_the_source_parameters(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "def largest(values: list[float], default: float | None = None) -> float" in stub
    assert "def smallest(values: list[float], default: float | None = None) -> float" in _section(stub, "class Stats")


def test_an_alias_of_an_alias_stays_an_alias(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "_internal/_typing.pyi")
        assert "CapStyle: TypeAlias = _CapLike" in stub and "CapStyles: TypeAlias = " in stub


def test_subscripted_c_types_are_named_where_they_are_importable(corpus):
    assert "def frozen_settings() -> types.MappingProxyType[str, int]" in _stub(corpus[1], "runtime.pyi")


def test_metaclass_built_in_a_function_is_left_out(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "class ABCShape:" in stub and "ABCMeta_" not in stub



def test_module_reading_stdin_is_stubbed(corpus):
    text = _stub(corpus[1], "_interactive.pyi")
    assert "ANSWER: str" in text and "def answer() -> str: ..." in text


def test_typeddict_fields_keep_the_alias_names_the_source_wrote(corpus):
    spec = _section(_stub(corpus[1], "runtime.pyi"), "class ShapeSpec")
    assert "    shape: ShapeLike\n" in spec and "    rows: RowArgument[int]\n" in spec


def test_names_from_the_packages_private_modules_and_local_lookalikes(corpus):
    stub = _stub(corpus[1], "palette/blend.pyi")
    assert "def opacity(level: Number) -> Number" in stub and "from .._internal._typing import Number" in stub
    assert "_t.Number" not in stub
    enum_line = next(line for line in stub.splitlines() if line.startswith("from enum import"))
    assert "Flag" not in [name.strip() for name in enum_line.split(" import ")[1].split(",")]
    assert "-> Mask: ...  # type: ignore[override]" in stub and "import override" not in stub


def test_builtin_mixin_enum_declares_the_enum_new(corpus):
    channel = _section(_stub(corpus[1], "palette/blend.pyi"), "class Channel")
    assert "def __new__(cls, value: str) -> Self: ..." in channel
    assert "def __new__" not in _section(_stub(corpus[1], "palette/blend.pyi"), "class Mode")


def test_rebound_private_alias_and_type_checking_generic_typeddict(corpus):
    stub = _stub(corpus[1], "palette/blend.pyi")
    assert "Path: TypeAlias = _Points" in stub
    assert "class Stop(TypedDict, Generic[_S]):" in stub and "    value: _S" in stub


def test_source_type_ignores_stay_on_the_def_line(corpus, source_only):
    for _, root in (corpus, source_only):
        bold = _section(_stub(root, "palette/blend.pyi"), "class BoldMask")
        assert "def scaled(  # type: ignore[override]" in bold


def test_placeholder_methods_and_restored_hash(corpus, source_only):
    stub = _stub(corpus[1], "palette/blend.pyi")
    assert "def __hash__(self) -> int: ...  # type: ignore[override]" in _section(stub, "class HashedMask")
    for _, root in (corpus, source_only):
        blender = _section(_stub(root, "palette/blend.pyi"), "class Blender")
        assert "def blend(self, a, b): ..." in blender and "NoReturn" not in blender


def test_final_attributes_enum_finals_and_computed_namedtuples(corpus, source_only):
    stub = _stub(corpus[1], "palette/blend.pyi")
    assert _section(stub, "class Tone").count("token") == 1
    assert "class Swatch(NamedTuple):" in stub and "    alpha: Any" in stub
    for _, root in (corpus, source_only):
        text = _stub(root, "palette/blend.pyi")
        assert re.search(r"    value: (typing\.)?Final = \.\.\.", _section(text, "class Sample"))
        assert "[*_SwatchBase._fields" not in text


def test_paramspec_descriptors_dataclass_subclasses_and_init_false_fields(corpus):
    stub = _stub(corpus[1], "palette/blend.pyi")
    assert "    def glow(self, radius: float = 2.0) -> str: ..." in _section(stub, "class Effects")
    assert "@dataclass(frozen=True)\nclass Gradient:" in stub
    assert "    cache: list[str] = field(init=False)" in _section(stub, "class Gradient")
    assert "@dataclass\nclass LinearGradient" not in stub and "class LinearGradient(Gradient):" in stub



def test_paramspec_preset_methods_keep_the_source_signature(corpus):
    stub = _stub(corpus[1], "palette/blend.pyi")
    darken = " ".join(_section(stub, "class _ShadeNames").split())
    assert "def darken(self, amount: float = 0.1, *, keep_alpha: bool = True) -> _A_co: ..." in one_line(darken)
    assert "class ToneShades(_ShadeNames[Gradient]):" in stub


def test_type_checking_preset_assignments_become_methods(corpus, source_only):
    for _, root in (corpus, source_only):
        names = " ".join(_section(_stub(root, "palette/blend.pyi"), "class _ShadeNames").split())
        assert "def lighten(self, amount: float = 0.1, *, clamp: bool = True) -> _A_co: ..." in one_line(names)
        assert "def pulse(self, depth: float = 0.5) -> _A_co: ..." in one_line(names)



def _shapes(root: Path) -> str:
    return one_line(" ".join(_section(_stub(root, "palette/presets_more.pyi"), "class Shapes").split()))


def test_preset_views_return_the_targets_own_type(corpus, source_only):
    assert "def circle(self, r: float, *, width: float = 1.0) -> Ring: ..." in _shapes(corpus[1])
    assert _shapes(corpus[1]).count("def circle(") == 1
    for _, root in (corpus, source_only):
        assert "def ring_at(self, r: float, *, width: float = 1.0) -> Ring: ..." in _shapes(root)


def test_preset_views_keep_every_overload_of_the_target(corpus, source_only):
    for _, root in (corpus, source_only):
        shapes = _shapes(root)
        assert "@overload def star_at(self, points: int) -> Star: ..." in shapes
        assert "@overload def star_at(self, center: tuple[float, float], r: float) -> Star: ..." in shapes


def test_preset_views_of_a_class_take_its_init_and_return_it(corpus, source_only):
    for _, root in (corpus, source_only):
        shapes = _shapes(root)
        assert "@overload def new_star(self, points: int) -> Star: ..." in shapes
        assert "@overload def new_star(self, center: tuple[float, float], r: float) -> Star: ..." in shapes
        assert "def new_ring(self, r: float, *, width: float = 1.0) -> Ring: ..." in shapes


def test_type_checking_staticmethod_assignments_become_static_methods(corpus, source_only):
    for _, root in (corpus, source_only):
        shapes = _shapes(root)
        assert "@overload @staticmethod def build(points: int) -> Star: ..." in shapes
        assert "@overload @staticmethod def build(center: tuple[float, float], r: float) -> Star: ..." in shapes
        assert "@staticmethod def build_ring(r: float, *, width: float = 1.0) -> Ring: ..." in shapes


def test_compat_alias_of_a_builtin_does_not_alias_itself(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "compat.pyi")
        assert "str: TypeAlias = builtins.str" in stub and "import builtins" in stub
        assert "str: TypeAlias = str\n" not in stub


def test_typeddict_qualifiers_once_and_no_runtime_type_names_from_defaults(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "    background: NotRequired[str]" in _section(stub, "class ExportSettings")
    assert "NotRequired[NotRequired" not in stub and "method-wrapper" not in stub
    assert "def register(name: str, add=...) -> None" in stub



def test_runtime_typevar_from_another_module_is_imported(corpus):
    stub = _stub(corpus[1], "palette/ramps.pyi")
    assert "def remap(fn: Callable[[T], float], value: T) -> float: ..." in stub
    assert "from .._internal._typing import T" in stub


def test_base_built_inside_a_function_is_replaced_by_its_named_ancestor(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "class SvgChecks(RenderChecks):" in stub and "Wrapper" not in stub


def test_untyped_union_alias_is_defined(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "Moment: TypeAlias = _dt.datetime | _dt.date" in stub and "def at(when: Moment) -> None: ..." in stub
    assert "import datetime as _dt" in stub


def test_type_checking_import_used_only_by_a_property_is_imported(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        assert "def zone(self) -> tzinfo: ..." in stub and re.search(r"from datetime import .*tzinfo", stub)


def test_base_built_at_run_time_under_an_unbound_name_is_replaced_by_its_ancestors(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "class TimedExport(Clock):" in stub and "WithHelpers" not in stub
    assert "def helper(self)" in _section(stub, "class TimedExport")  # the replaced base's own member is kept


def test_forward_reference_from_another_module_binds_through_that_module(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    section = " ".join(_section(stub, "class BufferedSink").split())
    assert "target: TextSink | None = None" in section and "from .attributes import TextSink\n" in stub


def test_metaclass_rewritten_qualname_still_gives_the_plain_name(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "class FinalStage(Stage):" in stub and "drawlib.runtime.Stage" not in stub


@pytest.mark.skipif(sys.platform == "emscripten", reason="no subprocess on Emscripten")
def test_stub_text_does_not_depend_on_hash_randomization(tmp_path):
    code = ("import sys, stubpy; sys.path.insert(0, sys.argv[1]); "
            "sys.stdout.write(stubpy.render(sys.argv[2]).text)")
    root = Path(__file__).resolve().parents[3] / "corpora" / "drawlib"
    texts = []
    for seed in ("1", "2", "3"):
        env = dict(os.environ, PYTHONHASHSEED=seed, PYTHONDONTWRITEBYTECODE="1")
        done = subprocess.run([sys.executable, "-c", code, str(root), str(root / "drawlib" / "runtime.py")],
                              env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, done.stderr
        texts.append(done.stdout)
    assert texts[0] == texts[1] == texts[2]
    section = _section(texts[0], "class Visitor")
    assert section.index("visit_Add") < section.index("visit_BitAnd") < section.index("visit_Div")


def test_inherited_typeddict_field_binds_through_the_base_module(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    section = _section(stub, "class BufferedOptions")
    assert re.search(r"endpoint: (typing\.)?Optional\[Endpoint\]", section) and "size: int" in section
    assert "target: TextSink" in section and "from .attributes import TextSink\n" in stub
    assert "from .sinks import Endpoint" in stub


def test_library_deprecation_helper_is_not_pep702_deprecated(corpus):
    stub = _stub(corpus[1], "runtime.pyi")
    assert "def draw_legacy(scene: str) -> None: ..." in stub
    assert "@deprecated('3.8'" not in stub and "alternative=" not in stub



def test_star_import_whose_names_the_module_redefines_is_expanded(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "kernels.pyi")
        assert "import *" not in stub and "from ._internal._kernels import scale as scale" in stub
        assert stub.count("def blend(") == 1 and "blend as blend" not in stub


def test_names_all_lists_that_exist_only_at_run_time(corpus):
    stub = _stub(corpus[1], "backend.pyi")
    assert "from ._internal._kernels import blend as blend, scale as scale" in stub or (
        "blend as blend" in stub and "scale as scale" in stub)
    assert "LIMIT: int" in stub


def test_bound_methods_of_a_module_instance_become_functions(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "formats.pyi")
        assert "def get(name: str) -> Format: ..." in stub
        assert "def list(kind: str | None = None) -> builtins.list[str]: ..." in stub and "import builtins" in stub


def test_classes_registered_into_all_at_run_time_are_stubbed(corpus):
    stub = _stub(corpus[1], "channels.pyi")
    assert "class RedChannel" in stub and "class BlueChannel" in stub and "def make_channel(" in stub


def test_star_imported_names_listed_in_all_are_not_redefined(corpus):
    stub = _stub(corpus[1], "kernels.pyi")
    assert "class " not in stub and "scale: " not in stub


def test_star_imported_name_is_not_re_exported_from_the_module_it_claims(corpus):
    stub = _stub(corpus[1], "ufuncs.pyi")
    assert "from .. import" not in stub and "from . import hypot" not in stub
    assert "_internal._ufuncs import" in stub


def test_property_calls_in_a_class_body_become_properties(corpus, source_only):
    for _, root in (corpus, source_only):
        section = _section(_stub(root, "handles.pyi"), "class Handle")
        assert "@property\n    def center(self) -> Point: ..." in section
        assert "@center.setter" in section and "Point) -> None: ..." in section
        assert "def span(self) -> float: ..." in section and "def tag(self)" in section


def test_class_members_declared_under_type_checking_are_kept(corpus, source_only):
    for _, root in (corpus, source_only):
        section = _section(_stub(root, "channels_typed.pyi"), "class Channels")
        assert "__dataclass_fields__: ClassVar[dict[str, Field[Any]]]" in section
        assert "depth: int" in section and "gamma: float" in section
        assert "def checked(self) -> bool: ..." in section and "def count(self) -> int: ..." in section
        assert "class Range:" in section and "def span(self) -> Channels.Range: ..." in section


def test_lazy_name_is_imported_from_a_module_that_binds_it(corpus):
    stub = _stub(corpus[1], "ops.pyi")
    assert "merge as merge" in stub and "_merge" not in stub and "from .. import" not in stub


def test_mapping_read_only_in_an_error_message_imports_nothing(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "swatches.pyi")
        assert "import" not in stub and "def __getattr__(name: str) -> int: ..." in stub


def test_protocol_overloads_and_decorated_overload_variants(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "protocols.pyi")
        drawer = _section(stub, "class Drawer")
        assert drawer.count("@overload\n    def __call__(") == 2
        assert "@overload\n@dataclass_transform()\ndef component(cls: type) -> type: ..." in stub


def test_module_type_checking_declarations_reach_the_stub_outside_all(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "components.pyi")
        assert "arc: int" in stub and "charts: _ChartGroup" in stub and "class _ChartGroup:" in stub


def test_required_from_a_merged_private_typeddict_base_is_imported(corpus):
    stub = _stub(corpus[1], "io/plain.pyi")
    assert "    width: Required[int]" in _section(stub, "class LineOptions")
    assert "import Required" in stub and "Incomplete" not in stub


def test_a_function_that_redefines_its_own_import_is_not_imported(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "compat.pyi")
        assert "def fnmatch(name: builtins.str, pattern: builtins.str) -> bool: ..." in stub
        assert "import fnmatch" not in stub and "std_fnmatch = fnmatch" in stub


def test_a_return_naming_an_unbindable_alias_is_written_from_its_value(corpus):
    stub = _stub(corpus[1], "retired.pyi")
    assert "def get(self, key: int) -> Decimal: ..." in stub and "def get(self, key: str) -> OrderedDict: ..." in stub
    assert "def pick(key: int) -> Decimal: ..." in stub and "def pick(key: str) -> OrderedDict: ..." in stub
    assert "def total(self, scale: Decimal) -> Decimal: ..." in stub and "def ordered(size: int) -> OrderedDict: ..." in stub
    assert "from decimal import Decimal" in stub and "Incomplete" not in stub and "_Exact" not in stub


def test_a_private_parameterized_alias_is_written_as_its_value(corpus):
    stub = _stub(corpus[1], "windows.pyi")
    assert "def window(span: tuple[int, int] | None = None) -> tuple[int, int]: ..." in stub
    assert "_spans" not in stub and "Span" not in stub


def test_annotation_naming_a_runtime_only_binding_is_written_as_its_value(corpus):
    stub = _stub(corpus[1], "tension.pyi")
    assert "tension: float" in stub
    assert "    smoothing: float" in stub and "    bias: float" in stub
    assert "Spline" not in stub


def test_special_class_fields_keep_their_aliases(corpus):
    stub = _stub(corpus[1], "fields.pyi")
    marker = _section(stub, "class Marker")
    assert "    at: Point\n    size: Scalar = 1\n    scale: InitVar[Scalar] = 1" in marker
    assert "def __init__(self, at: Point, size: Scalar = 1, scale: Scalar = 1) -> None: ..." in marker
    polyline = one_line(_section(stub, "class Polyline"))
    assert "points: Sequence[Point] = ()" in polyline
    assert "__init__(self, at: Point, size: Scalar = 1, scale: Scalar = 1, points: Sequence[Point] = ())" in polyline
    assert "    start: Point\n    width: Scalar = 0" in _section(stub, "class Span")
    assert "    anchor: Point\n    weight: Scalar" in _section(stub, "class Hints")
    assert "tuple[float, float]" not in stub.split("Point: TypeAlias = tuple[float, float]", 1)[1]
    assert "    endpoint: Endpoint | None" in _section(_stub(corpus[1], "sinks.pyi"), "class _SinkOptions")


def test_forward_reference_in_an_inlined_private_alias_binds_in_the_alias_module(corpus):
    stub = _stub(corpus[1], "headers.pyi")
    assert "from .meta import Meta\n" in stub and "_meta" not in stub
    assert "EMPTY: Meta | tuple[tuple[str, str], ...]" in stub
    assert ("def send(meta: Meta | tuple[tuple[str, str], ...] | None = None) -> Meta | tuple[tuple[str, str], ...]: ..."
            in one_line(stub))
    assert "Incomplete" not in stub and "MetaLike" not in stub



def test_typing_spellings_are_modern_in_types_only(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        listing = one_line(_section(stub, "class Listing"))
        assert "items: builtins.list[int]" in listing and "def list(self) -> builtins.list[str]" in listing
        assert "kind=typing.Dict, rows: dict[str, int] | None = None) -> dict[str, int]" in listing
        assert "builtins.builtins" not in stub and "Type," not in stub.split("from typing import ")[1].split("\n")[0]


def test_outer_class_members_do_not_shadow_builtins_in_a_nested_class(corpus, source_only):
    for _, root in (corpus, source_only):
        shelf = one_line(_section(_stub(root, "runtime.pyi"), "class Shelf"))
        assert "def list(self) -> builtins.list[str]" in shelf and "def cells(self) -> list[int]" in shelf


@pytest.mark.parametrize("imports", ["all", "none"])
def test_docstring_types_are_written_only_when_their_names_bind(imports):
    """A documented type outranks the default's in both modes: written when its names bind, else a comment."""
    config = Config(infer_types=True, imports=imports)
    backend = stubpy.render(CORPUS / "_gpu_backend.py", config=config).text  # from source: its import raises
    assert "from pathlib import Path\n" in backend
    assert "def load(\n    source: Path,\n    shader=None,  # type: GpuShader\n) -> Path: ..." in backend
    transform = stubpy.render(CORPUS / "transform.py", config=config).text
    assert "def centroid(\n    points: Iterable[Point],\n    scale=1.0,  # type: Ratio\n) -> Point: ..." in transform
    assert "def offset(point: Point, by: Point | float = 0.0) -> Point: ..." in transform


@pytest.mark.parametrize("imports", ["all", "none"])
def test_unbound_written_annotation_is_incomplete_before_the_last_gate(imports):
    result = stubpy.render(CORPUS / "_gpu_backend.py", config=Config(imports=imports))
    assert "from _typeshed import Incomplete\n" in result.text
    assert "def upload(scene: Incomplete) -> Incomplete: ..." in result.text and "Gpu" not in result.text
    assert not any("cannot bind" in d.message for d in result.diagnostics)


def test_runtime_annotation_printing_as_an_unbound_name_is_incomplete():
    result = stubpy.render(CORPUS / "transform.py")
    assert "def rotation(angle: Incomplete) -> Incomplete: ..." in result.text and "deg" not in result.text
    assert not any("cannot bind" in d.message for d in result.diagnostics)


def test_forwarded_private_class_the_stub_cannot_name_is_incomplete_before_the_last_gate(corpus):
    report, root = corpus  # ``wait(**options)`` expands ``_errors._wait``'s ``slot: _Slot | None``
    assert "def wait(*, slot: Incomplete | None = None) -> None: ..." in _stub(root, "standby.pyi")
    assert not [d for r in report.results for d in r.diagnostics if "standby" in str(d) and "were replaced" in str(d)]


def test_untyped_alias_the_stub_leaves_out_does_not_bind(source_only):
    report, root = source_only  # without imports ``Moment`` is only an ``Incomplete`` variable, so ``at`` cannot name it
    stub = _stub(root, "runtime.pyi")
    assert "def at(when: Incomplete) -> None: ..." in stub and "Moment: Incomplete" in stub and "when: Moment" not in stub
    assert not [d for r in report.results for d in r.diagnostics if "runtime" in str(d) and "were replaced" in str(d)]


@pytest.mark.parametrize("imports", ["all", "none"])
def test_the_last_gate_replaces_nothing(corpus, source_only, imports):
    report = (corpus if imports == "all" else source_only)[0]
    assert not [str(d) for r in report.results for d in r.diagnostics if "cannot bind were replaced" in str(d)]


def test_declaration_arguments_the_stub_cannot_name_use_their_runtime_value(corpus, source_only):
    imported, unimported = _stub(corpus[1], "anchors.pyi"), _stub(source_only[1], "anchors.pyi")
    assert 'PaintT = TypeVar("PaintT", bound=Color)' in imported and 'Swatch = NewType("Swatch", Color)' in imported
    assert 'PaintT = TypeVar("PaintT", bound=Incomplete)' in unimported and "Swatch: Incomplete" in unimported and "_Base" not in unimported


@pytest.mark.parametrize("imports", ["all", "none"])
def test_names_unpacked_from_a_call_take_their_element_of_its_return_annotation(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "catalog.pyi")
    for line in ("list_: Callable[[], list]", "get: Callable[[str], Item]",
                 "swatches: Callable[[], dict]", "small: int", "rest: list[int]"):
        assert line + "\n" in stub
    unannotated = "int" if imports == "all" else "Incomplete"  # no annotation, or one that does not line up
    assert all(f"{n}: {unannotated}\n" in stub for n in ("left", "right", "odd"))


@pytest.mark.parametrize("imports", ["all", "none"])
def test_names_from_a_literal_index_or_slice_of_a_call_take_those_elements(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "catalog.pyi")
    for line in ("first: Callable[[], list]", "third: Callable[[], dict]", "last: Callable[[], dict]",
                 "every: Callable[[str], Item]", "trimmed: tuple[Callable[[], list], Callable[[], dict]]",
                 "shifted: int", "spare: int", "picked: Incomplete"):
        assert line + "\n" in stub
    assert ("leftover: int\n" if imports == "all" else "leftover: Incomplete\n") in stub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_class_reexported_by_a_public_sibling_is_imported_from_it(corpus, source_only, imports):
    assert "from .marks import Mark\n" in _stub((corpus if imports == "all" else source_only)[1], "stamps.pyi")


@pytest.mark.parametrize("imports", ["all", "none"])
def test_class_reexported_by_its_package_is_imported_from_the_package(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "layers.pyi")
    assert "from .groups import Group\n" in stub and "groups.core" not in stub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_value_of_a_call_takes_the_callee_return_annotation_or_the_runtime_type(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "commands.pyi")
    assert "BASE: Grid\n" in stub
    assert ("LATTICE: Grid\n" if imports == "all" else "LATTICE: Incomplete\n") in stub


def test_function_a_decorator_replaces_with_an_instance_takes_its_class(corpus):
    stub = _stub(corpus[1], "commands.pyi")
    assert "app: Command\n" in stub and "run: Command\n" in stub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_function_a_stacked_decorator_factory_replaces_takes_its_class(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "commands.pyi")
    assert "main: Group\n" in stub
    assert ("loose: Group\n" if imports == "all" else "def loose(context: object) -> None: ...") in stub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_function_a_plain_decorator_annotated_with_a_class_replaces_takes_that_class(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "commands.pyi")
    assert "run: Command\n" in stub and "bundle: Group\n" in stub


def test_function_under_a_factory_annotated_with_a_class_stays_a_def_without_imports(source_only):
    assert "def tool(context: object) -> None: ..." in _stub(source_only[1], "commands.pyi")


@pytest.mark.parametrize("mode", ["corpus", "source_only"])
def test_aliases_of_a_private_package_stay_names_in_its_modules(mode, request):
    text = _stub(request.getfixturevalue(mode)[1], "_internal/walk.pyi")
    assert "from .structure import Chain, Joint, Span" in text
    assert "def segments(chain: Chain, span: Span = 0) -> Chain: ..." in text
    assert "def joints(chain: Chain) -> list[Joint]: ..." in text
    assert "last: Joint | None" in text and "chain: Chain\n" in text
    assert "Sequence" not in text


@pytest.mark.parametrize("imports", ["all", "none"])
def test_class_body_alias_takes_the_aliased_methods_signature(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "filters.pyi")
    body = _section(stub, "class Filter")
    assert "    def __call__(self, data: bytes) -> bytes: ...\n    def run(self, data: bytes) -> bytes: ...\n" in body
    assert "    @staticmethod\n    def passthrough(data: bytes) -> bytes: ..." in body
    assert "    @classmethod\n    def create(cls, level: int) -> Filter: ..." in body
    assert "    def name(self, label: str) -> str: ..." in body
    assert "def __rmul__(self, factor: float) -> Length: ..." in _stub(
        (corpus if imports == "all" else source_only)[1], "attributes/length.pyi")


@pytest.mark.parametrize("imports", ["all", "none"])
def test_dunders_the_class_body_defines_are_kept(corpus, source_only, imports):
    body = one_line(_section(_stub((corpus if imports == "all" else source_only)[1], "grids.pyi"), "class Grid"))
    assert "__array_priority__: int" in body
    assert "def __array__(self, dtype: Any = None, copy: bool | None = None) -> list[float]: ..." in body
    assert "def __array_function__(self, func: Any, types: Any, args: Any, kwargs: Any) -> Any: ..." in body
    assert "def __array_ufunc__(self, ufunc: Any, method: str, *inputs: Any, **kwargs: Any) -> Any: ..." in body
    assert "def __matmul__(self, other: Grid) -> Grid: ..." in body


@pytest.mark.parametrize("imports", ["all", "none"])
def test_written_type_ignore_on_an_overriding_property_is_kept(corpus, source_only, imports):
    stub = _stub((corpus if imports == "all" else source_only)[1], "runtime.pyi")
    assert "    @property\n    def __class__(self) -> type: ...  # type: ignore[override]" in stub
    assert "class _LazySettings:\n    def __getattribute__(self, name: str) -> Any: ..." in stub


@pytest.mark.parametrize("imports", ["all", "none"])
def test_descriptor_is_its_get_type_unless_set_accepts_another(corpus, source_only, imports):
    stub = _section(_stub((corpus if imports == "all" else source_only)[1], "gauges.pyi"), "class Gauge")
    for line in ("cx: LengthAttr", "width: Length", "span: Length", "level: Length", "ratio: float",
                 "mark: LooseSlot[Length]"):
        assert f"    {line}\n" in stub


def test_methods_made_by_assignment_keep_their_docstrings():
    stub = _section(stubpy.render(CORPUS / "gauges.py", config=Config(include_docstrings=True)).text, "class Gauge")
    assert 'def knob(self: Gauge) -> Knob:\n        """Add a knob to the gauge and return it."""' in stub
    assert 'def dial(self) -> Knob:\n        """A setting of a :class:`Gauge`."""' in stub


@pytest.mark.parametrize("mode", ["corpus", "source_only"])
def test_untyped_overrides_inherit_base_types(mode, request):
    text = _stub(request.getfixturevalue(mode)[1], "brushes/strokes.pyi")
    pen, quill, air = _section(text, "class Pen("), _section(text, "class Quill("), _section(text, "class Airbrush(")
    assert "def __init__(self, width, nib: int = 1) -> None" in pen
    assert one_line(_method(pen, "stroke")) == (
        "def stroke(self, length: float, *points: tuple[float, float], color: Color | None = None, "
        "**options: str) -> Color: ...")
    assert "def blot(self, size: int, /) -> bool" in pen
    assert 'smear: str = "soft"' in quill and "length: float," in quill and ") -> Color" in quill
    assert "def blot(self, amount, /) -> bool" in quill
    assert "length: object," in air and ") -> Color" in air
    assert "from ..color import Color" in text
    seal = _section(text, "class SealStamp(")
    assert "def imprint(self, value: int) -> int" in seal
    assert "def imprint_all(self, values): ..." in seal
    assert "def spray(self, mist): ..." in _section(text, "class FineNozzle(")


@pytest.mark.parametrize("imports", ["all", "none"])
def test_docstring_typed_base_and_the_switch(imports, tmp_path):
    out = tmp_path / "on"
    stubpy.generate(str(CORPUS / "brushes"), str(out), config=Config(imports=imports, infer_types=True))
    assert "def press(self, force: float) -> int" in next(out.rglob("strokes.pyi")).read_text(encoding="utf-8")
    off = tmp_path / "off"
    stubpy.generate(str(CORPUS / "brushes"), str(off), config=Config(imports=imports, types_from_base=False))
    assert "def stroke(self, length, *points" in one_line(next(off.rglob("strokes.pyi")).read_text(encoding="utf-8"))


def _init_doc(root: Path, cls: str) -> str:
    return _section(_stub(root, "inks.pyi"), f"class {cls}(").partition(") -> None:")[2]


@pytest.mark.parametrize("imports", ["all", "none"])
def test_forwarded_parameters_bring_their_descriptions_in_the_target_style(corpus, source_only, imports):
    root = (corpus if imports == "all" else source_only)[1]
    assert ("softness : float\n            Edge blur, from 0 to 1.\n        color : str\n            Paint colour, as a CSS "
            "name.\n        width\n            Stroke width in pixels.\n        **kwargs\n") in _init_doc(root, "SoftBrush")
    assert ("flow (int): Ink flow level.\n            nib (str): Nib shape.\n            ink (str): Ink colour.\n"
            in _init_doc(root, "FountainPen"))
    assert (":param glow: Fluorescent ink.\n        :param tip: Tip size in millimetres.\n        :type tip: float\n"
            "        :param scented: Whether the ink smells.\n" in _init_doc(root, "Highlighter"))


@pytest.mark.parametrize("imports", ["all", "none"])
def test_forwarded_descriptions_cross_styles_and_come_from_the_nearest_hop(corpus, source_only, imports):
    root = (corpus if imports == "all" else source_only)[1]
    assert ("wax (str): Wax hardness.\n            color (str): Paint colour, as a CSS name.\n"
            "            width: Stroke width in pixels.\n" in _init_doc(root, "Crayon"))
    stick = _init_doc(root, "Stick")
    assert "grain : int\n            Grain size.\n        color : str\n            Always a shade of grey here." in stick
    assert "width\n            Stroke width in pixels." in stick and "Paint colour" not in stick


@pytest.mark.parametrize("imports", ["all", "none"])
def test_unclear_target_docstrings_stay_as_they_are(corpus, source_only, imports):
    root = (corpus if imports == "all" else source_only)[1]
    assert _init_doc(root, "Spray").startswith(" ...")
    assert _init_doc(root, "Sponge").startswith(" ...")


@pytest.mark.parametrize("imports", ["all", "none"])
def test_too_many_forwarded_entries_become_a_see_also_reference(corpus, source_only, imports):
    root = (corpus if imports == "all" else source_only)[1]
    roller = _init_doc(root, "RollerStamp")
    assert "See Also\n        --------\n        Stamp.__init__ : Documents the forwarded parameters." in roller
    assert "a0" not in roller and "Pattern rows" not in roller


def test_forward_docs_can_be_turned_off():
    text = stubpy.render(CORPUS / "inks.py", config=Config(forward_docs=False)).text
    assert '"""' not in text
    capped = stubpy.render(CORPUS / "inks.py", config=Config(forward_docs_limit=1)).text
    assert "Brush : Documents the forwarded parameters." in _section(capped, "class SoftBrush(")


def test_rewrapped_plain_function_keeps_its_first_parameter(corpus):
    stub = one_line(_stub(corpus[1], "encoders.pyi"))
    assert "def write(self, sheet: Sheet, *, scale: float | None = None, dpi: int = 96) -> bytes: ..." in stub
    assert "def bump(self, x: int) -> int: ..." in stub


@pytest.mark.parametrize("mode", ["all", "none"])
@pytest.mark.parametrize(("rel", "line"), [
    ("document.pyi", "from .attributes import LengthLike"),
    ("document.pyi", "from .elements import AttrValue"),
    ("document.pyi", "from .elements.base import Element"),
    ("elements/_factory.pyi", "from ..attributes import LengthLike"),
    ("elements/_factory.pyi", "from ..path import PathBuilder, PathDataLike"),
    ("elements/shapes/_registry.pyi", "from ...attributes import LengthLike"),
    ("elements/effects.pyi", "from ..attributes.length import Length, LengthLike"),
])
def test_names_import_from_the_same_home_in_both_modes(rel, line, mode, corpus, source_only):
    """A name the stub adds comes from its shortest public re-export; the source's own import is kept."""
    root = (corpus if mode == "all" else source_only)[1]
    assert line in _stub(root, rel).splitlines()


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_function_shadowing_its_submodule_is_not_written_as_the_module(fixture, request):
    _, root = request.getfixturevalue(fixture)
    init = _stub(root, "shade/__init__.pyi")
    assert "swirl as swirl" in init
    assert not re.search(r"^from \. import .*\bswirl\b", init, re.M)
    assert "def swirl(" in _stub(root, "shade/swirl.pyi")


def test_local_class_values_are_typed_by_their_public_base(corpus, source_only):
    imported = _section(_stub(corpus[1], "sinks_local.pyi"), "class Board")
    assert "shared: Sink" in imported and "loose" not in imported
    for root in (corpus[1], source_only[1]):
        text = _stub(root, "sinks_local.pyi")
        assert "sink: Sink" in text and "deep: Sink" in text and "Any" not in text


def test_private_generic_alias_given_arguments_is_written_with_them(corpus):
    stub = one_line(_stub(corpus[1], "relay/encode.pyi"))
    assert "encoder: Callable[[int], bytes], fallback: Callable[[T], bytes] | None = None)" in stub
    assert ") -> Callable[[str], bytes]: ..." in stub and "][" not in stub


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_copied_signature_spells_a_typing_name_the_module_shadows(fixture, request):
    text = _stub(request.getfixturevalue(fixture)[1], "relay/encode.pyi")
    assert 'def run(x: float, mode: typing.Literal["up", "down"] = "up") -> float: ...' in text
    assert "import typing" in text.splitlines()


def test_value_of_a_generic_decorator_factory_keeps_no_unsolved_type_variables(corpus):
    text = _stub(corpus[1], "relay/encode.pyi")
    assert "def held(x: int) -> int: ..." in text and "Callable[P, R]" not in text and "P.args" not in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_star_of_a_module_without_all_reexports_its_imports_from_their_home(fixture, request):
    lines = _stub(request.getfixturevalue(fixture)[1], "relay/__init__.pyi").splitlines()
    assert "from .base import Lamp as Lamp" in lines
    assert any(ln.endswith("points import Switch as Switch, flip as flip") for ln in lines)
    assert not any(ln.startswith("from .base import") and "Switch" in ln for ln in lines)
    assert "import copy as copy" in lines and "from functools import reduce as reduce" in lines


def test_untyped_value_a_package_all_lists_through_a_star_is_kept(source_only):
    assert "solid: Switch" in _stub(source_only[1], "relay/points.pyi").splitlines()


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_overload_imported_for_type_checkers_only_stays_typing_overload(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "tools/pickers.pyi")
    assert "from typing import overload" in stub and stub.count("@overload") == 2


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_callable_attribute_bound_to_a_function_is_declared_once(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "tools/handlers.pyi")
    assert "    press: Callable[..., None]" in stub and "    loads: Callable[[str], Any]" in stub
    assert "def press" not in stub and "def loads" not in stub


def test_class_rebound_by_an_import_is_not_imported_too(corpus):
    stub = _stub(corpus[1], "tools/events.pyi")
    assert "class Event(NamedTuple):" in stub and "import Event" not in stub


def test_names_written_through_modules_bind_in_the_stub(corpus):
    stub = _stub(corpus[1], "tools/panel.pyi")
    assert "def name_of(func: types.FunctionType | types.MethodType | partial) -> str: ..." in stub
    assert 'mode: typing.Literal["fast", "exact"] | None = None' in stub
    assert "def wrap(target: _drawlib_elements_base.Element | list, size: int = 1) -> Element: ..." in stub
    assert "fmt." not in stub and "def describe(func: Callback | None = None) -> str: ..." in stub
    assert "import drawlib.tools.handlers" in stub


def test_names_written_through_modules_bind_without_importing(source_only):
    stub = _stub(source_only[1], "tools/panel.pyi")
    assert "fmt." not in stub and "def describe(func: Callback | None = None) -> str: ..." in stub
    assert "import drawlib.tools.handlers" in stub


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_all_extended_in_a_loop_reexports_the_runtime_names(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "tools/__init__.pyi")
    assert "from .handlers import Tool as Tool" in stub and "from .pickers import Picker as Picker" in stub


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 syntax needs Python 3.12+")
def test_pep695_bounds_import_their_names(corpus, source_only):
    for _, root in (corpus, source_only):
        text = _stub(root, f"_internal/{PEP695_MODULE}.pyi")
        assert "from collections.abc import Callable, Hashable, Iterable, Iterator" in text
        assert "class Keyed[K: Hashable]: ..." in text and "def keep[F: Callable[..., object]](func: F) -> F: ..." in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_a_base_class_imported_then_deleted_stays_in_its_module(fixture, request):
    root = request.getfixturevalue(fixture)[1]
    assert "class Compat(__switches):" in _stub(root, "flags/__init__.pyi")
    assert "class __switches:" in _stub(root, "flags/_base.pyi")


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_value_typed_by_an_overloaded_call_gets_each_variant(fixture, request):
    text = one_line(_stub(request.getfixturevalue(fixture)[1], "joints.pyi"))
    joined = "source: Node, target: Node, /, *, bend: float = 0.0, **kwargs: Any) -> Edge: ..."
    drawn = "x1: float, y1: float, x2: float, y2: float, *, width: float = 1.0) -> Segment: ..."
    assert f"@overload def segment({joined} @overload def segment({drawn}" in text
    assert f"@overload def segment(self, {joined} @overload def segment(self, {drawn}" in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
@pytest.mark.parametrize("rel", ["runs.pyi", "strides.pyi"])
def test_module_alias_a_sibling_only_imports_is_imported_from_its_module(rel, fixture, request):
    lines = _stub(request.getfixturevalue(fixture)[1], rel).splitlines()
    assert "import collections.abc as cabc" in lines and not any("_seqs" in ln for ln in lines)


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_forwarded_kwargs_never_reuse_the_variadic_name(fixture, request):
    text = one_line(_stub(request.getfixturevalue(fixture)[1], "captions.pyi"))
    assert "font: str | None = None" in text and "**font_: Any" in text and "**font:" not in text


def test_runtime_only_names_are_imported_from_a_module_that_does_not_import_them_back(corpus):
    lines = _stub(corpus[1], "kinds/table.pyi").splitlines()
    assert "from ._make import Dot as Dot, halfway as halfway" in lines
    assert not any(ln.startswith("from . import") for ln in lines)


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_property_alias_is_a_property_of_its_own_name(fixture, request):
    text = _stub(request.getfixturevalue(fixture)[1], "elements/shapes/_path.pyi")
    assert "@property\n    def data(self) -> PathData: ..." in text and "@data.setter\n    def data(self, value:" in text
    assert "@d.setter\n    def data" not in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_borrowed_class_and_module_functions_keep_their_signatures(fixture, request):
    text = one_line(_section(_stub(request.getfixturevalue(fixture)[1], "captions.pyi"), "class CaptionDesk:"))
    assert "@staticmethod def blank(content: str) -> Caption:" in text
    assert "@classmethod def sized(cls: type, size: float = 1.0) -> str:" in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_borrowed_class_method_names_the_class_it_is_read_from(fixture, request):
    text = one_line(_section(_stub(request.getfixturevalue(fixture)[1], "captions.pyi"), "class CaptionDesk:"))
    assert "@staticmethod def titled(content: str) -> Caption:" in text
    assert "@staticmethod def framed(content: str) -> Caption:" in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_borrowed_instance_method_keeps_self_as_a_parameter(fixture, request):
    text = one_line(_section(_stub(request.getfixturevalue(fixture)[1], "captions.pyi"), "class CaptionDesk:"))
    assert "@staticmethod def width(self: Caption, scale: float = 1.0):" in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_property_of_another_class_method_keeps_its_return(fixture, request):
    text = one_line(_section(_stub(request.getfixturevalue(fixture)[1], "captions.pyi"), "class CaptionDesk:"))
    assert "@property def length(self) -> int:" in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_alias_of_another_class_method_is_static_and_bound(fixture, request):
    text = one_line(_section(_stub(request.getfixturevalue(fixture)[1], "captions.pyi"), "class CaptionDesk:"))
    assert "@staticmethod def plain(content: str) -> Caption:" in text
    assert "def plain(cls" not in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_borrowed_overloaded_class_method_keeps_every_variant(fixture, request):
    text = one_line(_section(_stub(request.getfixturevalue(fixture)[1], "captions.pyi"), "class CaptionDesk:"))
    assert ("@overload @staticmethod def parse(raw: str) -> Caption: ... "
            "@overload @staticmethod def parse(raw: bytes) -> Caption: ...") in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_builtin_constructor_values_are_typed_in_both_modes(fixture, request):
    text = _stub(request.getfixturevalue(fixture)[1], "accel.pyi")
    assert "HAVE_SIMD: bool" in text and "LANE_COUNT: int" in text and "SIMD_VERSION: str" in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_cython_pure_mode_types_become_python_types(fixture, request):
    text = _stub(request.getfixturevalue(fixture)[1], "blur.pyi")
    assert "def box_blur(pixels: Buffer, radius: int = 1, wrap: bool = False) -> float: ..." in text
    assert "def channel_count(fmt: int, raw: Incomplete = None) -> int: ..." in text
    assert "def threshold(value: float, cut: float = 0.5, strict: bool = False) -> bool: ..." in text
    assert "def __init__(self, size: int, weights: Buffer) -> None: ..." in text and "size: int" in text
    assert " cy" not in text and "cython" not in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_private_name_listed_in_all_is_written_for_the_star_import(fixture, request):
    root = request.getfixturevalue(fixture)[1]
    text = _stub(root, "stencils/core.pyi")
    assert '__all__ = ["cut_mask", "_cut_mask"]' in text and "_cut_mask: Callable[..., Any]" in text
    assert "_cut_mask as _cut_mask" in _stub(root, "stencils/__init__.pyi")


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_private_base_reached_as_a_sibling_attribute_is_kept_in_the_sibling(fixture, request):
    root = request.getfixturevalue(fixture)[1]
    frames = _stub(root, "stencils/frames.pyi")
    assert "class _FrameReader:" in frames and "class _FrameWriter:" in frames
    readers = _stub(root, "stencils/readers.pyi")
    assert "_FrameReader):" in readers and "-> frames._FrameWriter" in readers and "Incomplete" not in readers


def test_unnameable_base_gives_its_fields_as_well_as_its_methods(corpus):
    text = _section(_stub(corpus[1], "presets.pyi"), "class Preset")
    assert "size: int" in text and "LABEL: str" in text and "def scale(self, factor: float) -> float: ..." in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_attribute_typed_from_a_method_type_variable_is_any_unless_the_class_binds_it(fixture, request):
    text = _stub(request.getfixturevalue(fixture)[1], "trays.pyi")
    assert "    box: Box[Any]\n    label: str\n" in _section(text, "class Tray:")
    assert "inner: Box[Any]" in _section(text, "class DeepTray(")
    assert "box: Box[_T]" in _section(text, "class TypedTray(") and "from typing import Any," in text


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_variadics_never_take_a_base_s_positional_parameters_as_keyword_only(fixture, request):
    text = _stub(request.getfixturevalue(fixture)[1], "trays.pyi")
    assert "def drop(self, *args: object, **kwargs: object) -> NoReturn: ..." in _section(text, "class SealedTray(")
    assert "def drop(self, *args, **kwargs)" in _section(text, "class LooseTray(")
    assert "def drop(self, *args, **kwargs)" in _section(text, "class KeyedTray(")
    assert "def drop(self, *args, **kwargs)" in _section(text, "class StubTray(")


def test_enum_for_type_checkers_only_writes_members_as_values(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "switches.pyi")
        passive = _section(stub, "class Passive")
        assert passive.startswith("class Passive(FastFlag):")
        assert "OFF = 0" in passive and "SQL = 2" in passive and "OFF:" not in passive


def test_a_type_ignore_on_an_annotated_class_attribute_is_kept(corpus, source_only):
    for _, root in (corpus, source_only):
        section = _section(_stub(root, "queries.pyi"), "class DynamicImpl")
        assert "query_class: type[Appender]  # type: ignore[assignment]" in section
        assert "extra: Any\n" in section


def test_module_hooks_bound_to_values_are_written_as_defs(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "hooks.pyi")
        assert "def __dir__() -> list[str]: ..." in stub and "def __getattr__(name: str) -> Any: ..." in stub


def test_module_hooks_name_builtins_the_module_shadows(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "listing.pyi")
        assert "def __getattr__(name: builtins.str) -> Any: ..." in stub
        assert "def __dir__() -> builtins.list[builtins.str]: ..." in stub


def test_nested_class_aliases_private_nested_types_and_nested_self(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "scripts.pyi")
        scripts = _section(stub, "class Scripts")
        assert scripts.count("class Greek(") == 1 and scripts.count("class Latin(") == 1
        assert "Ellas: TypeAlias = Greek" in scripts and "LATIN: TypeAlias = Latin" in scripts
        renderer = _section(stub, "class Renderer")
        assert "class _Cache(Protocol):" in renderer and "    cache: _Cache\n" in renderer
        assert "def save(self) -> Self: ..." in renderer or "def save(self) -> Renderer.Context: ..." in renderer


@pytest.mark.parametrize("imports", ["all", "none"])
def test_docstring_types_follow_the_section_layout(imports, tmp_path):
    stubpy.generate(str(CORPUS / "sketches.py"), str(tmp_path), config=Config(imports=imports, infer_types=True))
    stub = next(tmp_path.rglob("sketches.pyi")).read_text(encoding="utf-8")
    assert "def outline(opts=None, size=None)" in stub
    assert "def trace(points: list[tuple[float, float]], scale: float)" in stub
    assert "def hatch(spacing: list[float])" in stub


@pytest.mark.parametrize("mode", ["all", "none"])
def test_a_name_left_out_of_all_stays_when_a_sibling_reaches_it_through_the_module(corpus, source_only, mode):
    root = (corpus if mode == "all" else source_only)[1]
    assert "Visited: TypeAlias = Visitable" in _stub(root, "visits.pyi")
    assert "class Walk(visits.Visited):" in _stub(root, "visit_users.pyi")


@pytest.mark.parametrize("mode", ["all", "none"])
def test_a_receiver_keeps_its_name_when_a_parameter_is_called_self(corpus, source_only, mode):
    stub = _stub((corpus if mode == "all" else source_only)[1], "callbacks.pyi")
    assert "def __call__(s, self: Any, /) -> _T_co: ..." in stub
    assert "def __call__(s, self: Any, value: int, /) -> None: ..." in stub
    assert "def reset(self, x: int) -> None: ..." in stub


def test_class_level_annotations_name_their_own_nested_classes_bare(corpus, source_only):
    for _, root in (corpus, source_only):
        composer = _section(_stub(root, "scripts.pyi"), "class Composer")
        assert "    part_factory: type[Part[_P]]\n" in composer
        assert "def __init__(self, part_factory: type[Composer.Part[_P]] | None = None) -> None: ..." in composer


def test_a_package_reexports_what_it_imports_from_itself_by_absolute_name(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "kits/__init__.pyi")
        assert "from drawlib.kits import brushes as brushes" in stub
        assert "from drawlib.kits.brushes import Brush as Brush" in stub and "ramp" not in stub


def test_a_cython_extension_type_argument_defaulting_to_none_admits_none(corpus, source_only):
    for _, root in (corpus, source_only):
        assert "def mix(kernel: Kernel, other: Kernel | None = None, scale: float = 1.0) -> float: ..." in _stub(
            root, "blur.pyi")


def test_builtin_decorators_are_qualified_where_a_class_member_hides_them(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "runtime.pyi")
        tally = _section(stub, "class Tally")
        assert "    @builtins.property\n    def total(self) -> int: ..." in tally
        assert "    @builtins.classmethod\n    def empty(cls) -> Tally: ..." in tally
        assert "    property: str\n" in tally and "import builtins" in stub


def test_abstract_subclasses_name_their_metaclass(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "passes.pyi")
        assert "class FramePass(Pass, metaclass=ABCMeta):" in stub
        assert "class LateStage(Stage, metaclass=ABCMeta):" in stub
        assert "class Clear(FramePass):" in stub and "class Stage(ABC):" in stub
        assert "from abc import ABC, ABCMeta, abstractmethod" in stub


def test_a_name_a_package_has_only_through_a_star_import_is_exported_by_the_module_the_star_reads(corpus, source_only):
    for _, root in (corpus, source_only):
        sources = _stub(root, "feeds/sources.pyi")
        assert "from ._base import Filtered as Filtered" in sources or "import Filtered as Filtered" in sources
        assert "from drawlib.feeds import Filtered" in _stub(root, "feeds/readers.pyi")


def test_a_module_alias_re_exported_from_a_sibling_imports_the_module(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "xml_compat.pyi")
        assert "import xml.etree.ElementTree as ET" in stub and "import ET" not in stub
        assert "from ._xml import parse as parse" in stub


def test_names_bound_to_builtins_are_written_as_aliases(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "legacy_errors.pyi")
        assert "\nDrawIOError = IOError\n" in stub and "\nerror = OSError\n" in stub and "\nread_text = open\n" in stub
        assert "DrawTimeout: TypeAlias = TimeoutError" in stub and "from ._errors import TimeoutError" in stub


def test_module_aliases_bound_for_type_checkers_only_are_written(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "preloaded.pyi")
        assert "from drawlib import color as _color" in stub and "import drawlib.markup as _markup" in stub
        assert "\ncolor = _color\n" in stub and "\nmarkup = _markup\n" in stub
        assert "\nreaders = _feed_readers\n" in stub  # a module only because ``feeds`` imports it as one


def test_names_bound_by_imports_in_version_branches_are_exported(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "branch_exports.pyi")
        assert "    from warnings import deprecated as deprecated\n" in stub
        assert "    from typing_extensions import deprecated as deprecated\n" in stub
        assert "    from types import CapsuleType as CapsuleType\n" in stub  # another module imports it
        users = _stub(root, "branch_users.pyi")  # not types.CapsuleType: that exists only from 3.13
        assert "from .branch_exports import CapsuleType, deprecated" in users


def test_forwarded_parameters_take_types_from_the_docstring_that_documents_them(corpus, source_only):
    """Source-only stubs had none; a super() chain takes the nearest ancestor's (here Dashed's float)."""
    for _, root in (corpus, source_only):
        dotted = _stub(root, "documented_chain.pyi").split("class Dotted")[1]
        assert "width: float = 1" in dotted and "cap: str | None = None" in dotted


def test_an_import_error_fallback_import_of_a_found_name_is_left_out(corpus, source_only):
    """The fallback's import of an uninstalled package won, as the later binding (kombu's cached_property)."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "memo.pyi")
        assert "from functools import cached_property as _cached_property" in stub
        assert "never_installed" not in stub


def test_dunders_whose_return_python_ignores_return_none(corpus, source_only):
    """``return self`` in a subclass's ``__setstate__`` was written ``-> Container``, overriding ``-> None``."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "pickled.pyi")
        assert stub.count("def __setstate__(self, state) -> None: ...") == 2


def test_an_identity_typed_decorator_keeps_the_signature_of_the_def(corpus, source_only):
    """A wrapper without ``functools.wraps`` gave ``(*args: Any, **kwargs: Any) -> Any`` (bokeh's notify_owner)."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "notifying.pyi")
        assert "    def extend_all(self, values: Iterable[int]) -> Points: ..." in stub
        assert "def total(values: Iterable[int], start: int = 0) -> int: ..." in stub
    assert "def untyped_total(values: Iterable[int]) -> Any: ..." in _stub(corpus[1], "notifying.pyi")  # untouched


def test_only_the_star_import_a_runtime_flag_took_is_written(corpus):
    """Both stars made the untaken backend's names win (numba.cuda's simulator_init over device_init)."""
    stub = _stub(corpus[1], "engines/__init__.pyi")
    assert "from ._native import *" in stub and "_simulated" not in stub


def test_a_class_or_def_rebound_under_a_version_branch_is_written_once(corpus, source_only):
    """``Math_unary = infer_global(math.exp2)(Math_unary)`` under ``if sys.version_info`` redefined the class."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "registrations.pyi")
        assert "class Unary:" in stub and "def scale(value: float) -> float: ..." in stub
        assert "sys.version_info" not in stub and stub.count("Unary") == 1 and stub.count("scale") == 1


def test_a_declared_variable_reassigned_per_platform_is_declared_once(corpus, source_only):
    for _, root in (corpus, source_only):
        stub = _stub(root, "platform_handles.pyi")
        assert stub.count("loader:") == 1 and "\nloader: Any\n" in stub and "sys.platform" not in stub


def test_protocols_keep_their_private_members(corpus, source_only):
    """Without the private markers both protocols are empty and the second overload can never match."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "client_protocols.pyi")
        assert "class SyncClient(Protocol):\n    _is_async_client: Literal[False]\n" in stub
        assert "    _is_async_client: Literal[True]\n" in stub and "    def _send(self, payload: bytes) -> None: ..." in stub
        assert "_is_protocol" not in stub and "_abc_impl" not in stub and "_is_runtime_protocol" not in stub


def test_classes_whose_metaclass_refuses_unknown_attributes_are_written(corpus, source_only):
    """The Protocol check must not run the metaclass's ``__getattr__``."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "refusing.pyi")
        assert "class Refusing(metaclass=RefusingType):" in stub
        assert "class Outline(Refusing):\n    def length(self) -> float: ..." in stub


def test_a_protocol_subclass_leaving_an_annotated_attribute_undefined_names_abcmeta(corpus, source_only):
    """mypy reports such a class in a stub unless it names its metaclass (redis's command mixins)."""
    for _, root in (corpus, source_only):
        protocols, impl = _stub(root, "client_protocols.pyi"), _stub(root, "client_impl.pyi")
        assert "class FlushCommands(CommandsProtocol, metaclass=ABCMeta):" in protocols
        assert "class FlushingClient(FlushCommands, LocalClient):" in protocols
        assert "class TrimCommands(AsyncFlushCommands, metaclass=ABCMeta):" in protocols  # through a class alias
        assert "class LocalClient(CommandsProtocol):" in protocols
        assert "class EchoCommands(CommandsProtocol, metaclass=ABCMeta):" in impl
        assert "class LazyClient(CommandsProtocol):" in impl
        assert "from abc import ABCMeta" in protocols and "from abc import ABCMeta" in impl
        assert "    push_handler: Callable[[bytes], object] | None = ...\n" in protocols  # implemented, not abstract
        assert "class ReplyParser(PushParser):" in protocols


def test_a_protocol_subclass_declares_the_attributes_the_protocol_only_annotates(corpus, source_only):
    """Undeclared, mypy reports the class has abstract attributes (redis's ``_event_dispatcher``, a private
    ``cached_property`` on ``Redis``)."""
    for _, root in (corpus, source_only):
        local = _stub(root, "client_protocols.pyi").split("class LocalClient")[1].split("\nclass ")[0]
        assert "    _event_dispatcher: Dispatcher\n" in local
        impl = _stub(root, "client_impl.pyi")
        for name in ("RemoteClient", "LazyClient"):  # assigned in __init__, or a private cached_property
            assert "    _event_dispatcher: Any\n" in impl.split(f"class {name}")[1].split("\nclass ")[0]


def test_dataclass_fields_keep_init_false_and_keyword_only(corpus, source_only):
    """Source-only stubs wrote ``field(init=False)`` and ``field(kw_only=True)`` as ``= ...`` and dropped ``_: KW_ONLY``,
    making them positional ``__init__`` parameters; import mode wrote a kw-only field without a default after one
    with a default, which mypy rejects."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "keyword_fields.pyi")
        stroke = stub[stub.index("class Stroke"):stub.index("class Close")]
        assert stroke.index("opacity: float") < stroke.index("    _: KW_ONLY\n    cap: str\n    join: str")
        close = stub[stub.index("class Close"):stub.index("class Anchor")]
        assert "    _: KW_ONLY\n    relative: bool" in close
        anchor = stub[stub.index("class Anchor"):stub.index("class Options")]
        assert anchor.count("KW_ONLY") == 1 and "    x: float\n    _: KW_ONLY\n    y: float" in anchor
        assert "KW_ONLY" not in stub[stub.index("class Options"):]
    assert "    cache: str = field(init=False)" in _stub(source_only[1], "keyword_fields.pyi")


def test_an_annotated_all_limits_the_stub(corpus, source_only):
    """``__all__: Final = (...)`` was read as a plain variable: source-only stubs had no ``__all__`` and kept every
    public name (docutils utils/_typing)."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "listed.pyi")
        assert '__all__ = ["blend", "Swatch"]' in stub
        assert "class Swatch" in stub and "def blend(" in stub and "helper_not_listed" not in stub


def test_classes_a_module_binds_only_at_run_time(corpus):
    """numpy's numerictypes fills ``globals()`` with its scalar types: their stub was missing, so ``from
    .numerictypes import bool_`` failed in every importer, and ``generic = allTypes["generic"]`` was an
    ``Incomplete`` the new classes could not inherit from."""
    stub = _stub(corpus[1], "runtime_kinds.pyi")
    assert "from collections import Counter as Counter, OrderedDict as ordered" in stub
    assert "from fractions import Fraction as ratio" in stub
    assert "class Scalar:\n    size: int\n\n    def scaled(self, k: int) -> int: ..." in stub
    assert "scalar: TypeAlias = Scalar" in stub and "class Tally(Counter): ..." in stub
    assert "Incomplete" not in stub


def test_each_submodule_an_annotation_reaches_is_imported(corpus, source_only):
    """``import drawlib.attributes.length`` bound ``drawlib``, so ``drawlib.palette.blend.Mask`` was written without
    importing ``drawlib.palette.blend`` (numba ``ir_utils``: ``numba.core.compiler`` "not a known attribute")."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "submodule_refs.pyi")
        lines = set(stub.splitlines())
        assert {"import drawlib.palette.blend", "import drawlib.attributes.values"} <= lines, stub


def test_a_deleted_class_that_types_a_kept_name_is_declared(corpus, source_only):
    """``registry = _Registry()`` then ``del _Registry``: both classes were left out, and ``registry`` with them
    (numba's ``rtsys``, which ``numba.core.runtime`` re-exports)."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "singleton.pyi")
        assert "class _Registry" in stub and "registry: _Registry" in stub, stub
        assert "_Scratch" not in stub


def test_an_import_the_module_rebinds_at_run_time_is_not_written(corpus):
    """``from builtins import bool``, then ``globals()`` binds ``bool`` to the module's own class (numpy's
    numerictypes): the stub re-exported the builtin, so ``bool_`` (an alias of the class) was left out."""
    stub = _stub(corpus[1], "rebound.pyi")
    assert "from builtins import bool" not in stub
    assert "class bool:" in stub and "bool_: TypeAlias = bool" in stub
    assert "def is_on(value: object) -> builtins.bool: ..." in stub
    assert "def __eq__(self, other: object) -> builtins.bool: ..." in stub


def test_an_annotation_written_as_a_call_is_not_kept(corpus, source_only):
    """``value: Range(0, 1)`` was copied into the stub, which no type checker accepts (a validator library's
    ``Validated(int)``); inside ``Annotated``'s metadata a call is fine."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "call_hints.pyi")
        assert "def clip(value: Incomplete, scale: float = 1.0) -> float: ..." in stub, stub
        assert "def scaled(value: Annotated[float, Range(0, 1)]) -> float: ..." in stub


def test_inferred_types_name_the_builtin_a_star_import_rebinds(corpus):
    """``from drawlib.rebound import *`` binds ``bool`` to that module's class (numpy's numeric): ``subok=True``
    was typed ``bool``, which pyright then read as that class (``Literal[True]`` not assignable)."""
    stub = _stub(corpus[1], "rebound_user.pyi")
    assert "def zeros_like(shape, subok: builtins.bool = True, order: str = \"K\"): ..." in stub, stub
    assert "level: builtins.bool" in stub


def test_an_instance_of_a_subscripted_generic_call_keeps_its_type_arguments(corpus, source_only):
    """``box = Slot[int]()``: the run-time type is the bare ``Slot``, so the arguments come from the call; without
    importing, class attributes made by a module class's call were left out."""
    stub = _stub(corpus[1], "generic_calls.pyi")
    assert "    box: Slot[int]\n" in stub and "    plain: Slot\n" in stub and "level: Slot[str]\n" in stub, stub
    stub = _stub(source_only[1], "generic_calls.pyi")
    assert "    box: Slot[int]\n" in stub and "    plain: Slot\n" in stub and "level: Slot[str]\n" in stub, stub


def test_a_type_checking_declaration_in_a_class_body_wins_over_the_run_time_value(corpus, source_only):
    """``if TYPE_CHECKING: apply: _Settable`` / ``else: apply = _Shortcut()``: the descriptor's ``__get__`` returns
    a function, which became ``def apply(self)``."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "shortcuts.pyi")
        assert "\n    apply: _Settable\n" in stub and "def apply" not in stub, stub


def test_a_settable_paramspec_descriptor_keeps_its_call_and_helpers(corpus, source_only):
    """``hatch = _settable(Hatch)`` builds a descriptor with ``__get__ -> Callable[P, R]`` and a ``__set__``: it
    became ``def hatch(self, angle, ...)``, so assigning ``brush.hatch = "url(#h)"`` failed to type check."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "shortcuts.pyi")
        assert "    hatch = _settable(Hatch)\n" in stub and "def hatch" not in stub, stub
        assert "class _Assignable(Protocol[P, R_co]):" in stub, stub
        assert "def _settable(cls: Callable[P, R]) -> _Assignable[P, R]: ..." in stub, stub


def test_a_decorator_that_keeps_the_parameters_gives_the_return_type(corpus, source_only):
    """``@chainable`` is typed ``Callable[Concatenate[S, P], object] -> Callable[Concatenate[S, P], S]``: the
    method returns its receiver, but the stub kept ``-> None``."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "pen.pyi")
        assert "def move(self, dx: float, dy: float = 0.0) -> Self: ..." in stub, stub
        assert "def tap(self) -> int: ..." in stub and "def flush(force: bool = False) -> int: ..." in stub
        assert "def lookup(self) -> str: ..." in stub and "import Self" in stub
        assert "def stroke(self) -> float: ..." in stub
        assert "def shift(self, dx: float) -> Self: ..." in stub and "def nudge(self) -> Self: ..." in stub
        assert "def trace(self) -> float: ..." in stub and "def flush_all() -> int: ..." in stub


def test_a_namedtuple_body_keeps_its_descriptors_and_overloads(corpus, source_only):
    """Imported, a NamedTuple was written by its own generator: fields and one signature per method, so a class-level
    descriptor (``middle = _Middle()``) vanished and ``@overload`` variants collapsed into the implementation."""
    for _, root in (corpus, source_only):
        stub = _section(_stub(root, "extent.pyi"), "class _Corners(")
        assert "    middle: float\n" in stub and stub.count("@overload") == 2, stub
        assert "def shifted(self, by: tuple[float, float]) -> _Corners: ..." in stub
        assert "def shifted(self, by: Any)" not in stub and "_make" not in stub


def test_a_dataclass_transform_keeps_field_defaults_and_marks_only_its_own_class(corpus, source_only):
    """Fields of a class a ``dataclass_transform`` applies to (metaclass, base or decorator) lost their defaults, so
    ``Frame(2.0)`` was missing ``height``; imported, every class under the marked metaclass was decorated too."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "models.pyi")
        for line in ("    height: float = ...\n", "    weight: int = ...\n", "    count: int = ...\n",
                     "    width: float\n", "    key: str\n", "    name: str\n"):
            assert line in stub, (line, stub)
        assert stub.count("@dataclass_transform()\n") == 3, stub


def test_a_dataclass_transform_class_decorator_is_kept(corpus, source_only):
    """``@component("charts.bar")``, whose first overload carries ``dataclass_transform``, was dropped: a checker
    then used the base's ``__init__(*args, **kwargs)`` and never checked the fields."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "charting.pyi").replace("'", '"')
        assert '@component("charts.bar")\nclass Bar(Chart):' in stub, stub
        kinds = _stub(root, "chart_kinds.pyi").replace("'", '"')
        for line in ("@component\nclass Line(", '@charting.component("charts.area", frozen=True)\nclass Area(',
                     "@component(frozen=True)\nclass Pie(", "from drawlib.charting import Chart, component"):
            assert line in kinds, (line, kinds)
        assert "@entity\nclass Item" in _stub(root, "models.pyi")


def test_a_run_time_attribute_of_a_dataclass_transform_class_is_a_class_variable(corpus):
    """A decorator's ``setattr`` on a transformed class is no field: a bare annotation after defaulted fields is an error."""
    stub = _stub(corpus[1], "charting.pyi")
    assert "    parameters: ClassVar[tuple]" in stub, stub



def test_a_helper_whose_set_name_puts_a_function_on_the_class_is_no_attribute_type(corpus, source_only):
    """``get_xlabel = _forward("xaxis", "get_label")``, where ``_forward.__set_name__`` sets a function on the class:
    the stub declared ``get_xlabel: _forward`` beside the live ``def get_xlabel`` (mypy no-redef)."""
    stub = _stub(corpus[1], "forwarders.pyi")
    assert "def get_xlabel(self" in stub and "get_xlabel: " not in stub, stub
    stub = _stub(source_only[1], "forwarders.pyi")
    assert "    get_xlabel: Any\n" in stub and "_forward\n" not in stub.split("class Plot")[1], stub


def test_a_default_class_named_like_a_builtin_is_not_imported_by_that_name(corpus):
    """``dtype=MaskType`` where ``MaskType = sc.bool`` (numpy.ma's ``make_mask``): the stub imported
    ``from . import bool``, so every ``bool`` in it meant the package's class."""
    stub = _stub(corpus[1], "scalars/masks.pyi")
    assert not re.search(r"^from \S+ import (.*, )?bool\b", stub, re.M), stub
    assert "dtype: type = scalars.bool" in stub and "copy: bool = False" in stub, stub


def test_a_class_whose_package_gets_it_back_is_imported_from_where_it_is_defined(corpus):
    """``Base.__module__`` is ``drawlib.cyc``, which star-imports ``kinds``, the module using it (numpy's
    ``generic``: ``from .. import generic`` in numerictypes led back to itself, so ``np.generic`` was a module to
    pyright and every ``NDArray[np.float64]`` failed to specialize)."""
    stub = _stub(corpus[1], "cyc/kinds.pyi")
    assert "from ._impl import Base as Base" in stub and "class Leaf(Base): ..." in stub, stub
    assert "from . import Base" not in stub and "Incomplete" not in stub


def test_a_none_default_widens_an_annotation_that_leaves_none_out(corpus, source_only):
    """``parent: Node = None`` is an implicit Optional, which type checkers reject in a stub (sympy's ANTLR parser:
    118 pyright reportArgumentType); annotations that already take ``None`` stay as written."""
    for _, root in (corpus, source_only):
        stub = one_line(_section(_stub(root, "implicit_none.pyi"), "def attach("))
        assert "parent: Node | None = None" in stub and "depth: int | None = None" in stub, stub
        assert "data: Any = None" in stub and "| None | None" not in stub
        stub = one_line(_section(_stub(root, "implicit_none.pyi"), "def measure("))
        assert "step: Decimal | None = None" in stub and "day: datetime.date | None = None" in stub, stub
        assert "sizing: Sizing | None = None" in stub and "size: MaybeSize = None" in stub


def test_a_builtin_the_module_rebinds_stays_qualified_in_a_foreign_annotation(corpus):
    """``list = registry.list`` binds ``list`` to a function whose ``builtins.list[str]`` return was written in the
    registry's module; rendered from the run-time annotation it lost ``builtins.`` (pyright: ``Expected class but
    received "() -> Unknown"``)."""
    stub = _stub(corpus[1], "lookup/__init__.pyi")
    assert "def list() -> builtins.list[str]: ..." in stub, stub
    assert "def names() -> builtins.list[str]: ..." in stub and "import builtins" in stub


def test_a_class_deriving_from_a_named_namedtuple_keeps_its_bases(corpus):
    """``Box(_Fields, Points)`` was stubbed as ``Box(NamedTuple)`` with ``Any`` fields, losing the
    mixin's properties (``top_left``, ``center``) and ``_Fields`` itself."""
    stub = _stub(corpus[1], "extent.pyi")
    assert "class _Corners(NamedTuple):\n    left: float\n    right: float\n" in stub, stub
    assert "class Extent(_Corners, Measures):" in stub and "def widen(self, by: float) -> Extent: ..." in stub
    assert "class Span(NamedTuple):\n    start: Any\n    stop: Any\n" in stub


def test_assigning_an_inherited_property_declares_no_attribute(corpus, source_only):
    """``self.background = v`` in ``__init__`` goes through the inherited property's setter; a ``background: bool |
    str`` line hid the property, so reading it gave the setter's type, not the getter's."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "sheet.pyi")
        assert "background" not in stub.partition("def __init__")[0] and "    title: str\n" in stub, stub


def test_public_computed_value_is_declared_even_without_all(corpus, source_only):
    assert "BUILD: str" in _stub(corpus[1], "runtime.pyi")
    unimported = _stub(source_only[1], "runtime.pyi")
    assert "BUILD: Incomplete" in unimported
    assert "codec: Incomplete" not in unimported and "import json as codec" in unimported


def test_function_a_factory_returns_is_a_def(corpus, source_only):
    assert "def crimson(alpha: float = 1.0) -> str: ..." in _stub(corpus[1], "runtime.pyi")
    assert "crimson: Incomplete" in _stub(source_only[1], "runtime.pyi")
    assert not [d for r in corpus[0].results for d in r.diagnostics if "crimson" in str(d) and "uninformative" in str(d)]


def test_names_only_the_run_time_binds_are_in_the_imported_stub(corpus, source_only):
    imported, unimported = _stub(corpus[1], "runtime.pyi"), _stub(source_only[1], "runtime.pyi")
    assert "def vermilion(alpha: float = 1.0) -> str: ..." in imported and "TINTS: int" in imported
    assert "vermilion" not in unimported and "TINTS" not in unimported
    assert "def and(" not in imported and "and:" not in imported  # a keyword, which no stub can declare
    assert "Shade" not in imported  # a class a factory builds, unlisted


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_attribute_from_a_parameter_takes_its_default_type(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "margins.pyi")
    for line in ("top: float", "left: int", "label: str", "hidden: bool", "ratio: float", "ref: Any"):
        assert f"    {line}\n" in stub, (line, stub)


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_module_a_class_member_shadows_is_imported_under_an_alias(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "streams.pyi")
    assert "import socket as _socket" in stub and "def peer(self) -> _socket.socket: ..." in stub
    assert "socket: _socket.socket | None" in stub and " socket.socket" not in stub


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_class_a_sibling_reaches_through_the_module_is_kept_outside_all(fixture, request):
    root = request.getfixturevalue(fixture)[1]
    assert "start: ticks.Tick" in _stub(root, "meters.pyi")
    assert "class Tick:" in _stub(root, "ticks.pyi")


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_display_protocol_methods_are_kept_as_public(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "preview.pyi")
    for name in ("_repr_svg_", "_repr_html_", "_repr_mimebundle_", "_ipython_display_", "_ipython_key_completions_"):
        assert f"def {name}(" in stub, (name, stub)
    assert "_helper" not in stub and "_shade" not in stub and "_repr_html_title" not in stub


def test_a_name_imported_per_flag_binds_the_import_that_ran(corpus):
    stub = _stub(corpus[1], "hosted.pyi")
    assert "from . import _host_primary as _host" in stub and "_host_secondary" not in stub, stub
    assert "CHANNEL: _host.Channel" in stub


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_a_chain_through_a_module_the_stub_does_not_export_is_bound_from_its_home(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "framebuffer.pyi")
    assert "surface.core" not in stub and "def load() -> PixelGrid | None: ..." in stub, stub
    assert "from ._pixels import PixelGrid" in stub or "from drawlib._pixels import PixelGrid" in stub


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_a_chain_through_a_type_checking_import_is_checked_too(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "pixmaps.pyi")
    assert "_qtshim" not in stub and "-> Pixmap: ..." in stub and "import Color as Pixmap" in stub, stub


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_a_platform_a_module_asserts_guards_what_follows(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "_winonly.pyi")
    assert "import sys" in stub and 'if sys.platform != "win32":\n    class Poller:\n' in stub, stub
    assert "\nclass Waiters:\n" in stub  # before the assertion: on every platform


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_an_ignored_import_keeps_its_comment_apart_from_plain_names(fixture, request):
    stub = _stub(request.getfixturevalue(fixture)[1], "openflags.pyi")
    assert "from os import O_RDONLY as O_RDONLY\n" in stub, stub
    assert "from os import O_TTY_INIT as O_TTY_INIT, O_WRONLY as O_WRONLY  # type: ignore[attr-defined]" in stub


@pytest.mark.parametrize("which", ["corpus", "source_only"])
def test_unannotated_override_of_a_base_classvar_inherits_it(which, request):
    text = _stub(request.getfixturevalue(which)[1], "configured.pyi")
    assert "config: ClassVar[dict[str, object]]" in _section(text, "class Model(")
    assert "config" not in _section(text, "class Open(")
    assert "config" not in _section(text, "class Contact(")


@pytest.mark.parametrize("which", ["corpus", "source_only"])
def test_metaclass_set_method_a_base_declares_is_inherited(which, request):
    text = _stub(request.getfixturevalue(which)[1], "configured.pyi")
    assert "encoder: ClassVar[Callable[[Any], Any]]" in _section(text, "class Model(")
    assert "encoder" not in _section(text, "class Open(")
    assert "encoder" not in _section(text, "class Contact(")


@pytest.mark.parametrize("which", ["corpus", "source_only"])
def test_stdlib_base_classvar_and_runtime_only_attribute_are_inherited(which, request):
    stub = _stub(request.getfixturevalue(which)[1], "templated.pyi")
    assert _section(stub, "class Percent(").rstrip() == "class Percent(Template): ..."


def test_signature_changing_decorators_and_method_aliases(corpus, source_only):
    """``@effect`` returns a Protocol and ``@tint`` a ``Callable`` alias: the name takes that type, not the def's
    signature; ``__call__ = register`` keeps register's overloads."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "effects.pyi")
        assert "fire: EffectFunction" in stub and "sepia: Tint" in stub, stub
        assert "def fire" not in stub and "def sepia" not in stub
        assert "@overload\n    def __call__(self, *, name: str) -> Callable[[F], F]: ..." in stub
        assert "fn=None" not in stub and "rescale = scale" in stub


@pytest.mark.parametrize("fixture", ["corpus", "source_only"])
def test_overridden_final_class_attributes_lose_final_with_a_warning(fixture, request):
    report, root = request.getfixturevalue(fixture)
    base = _section(_stub(root, "nodes/__init__.pyi"), "class Element(")
    assert "tagname: str" in base and "valid_attributes: tuple[str, ...]" in base
    assert "content_model: ClassVar[tuple[str, ...]]" in base and 'unique: Final = "kept"' in base
    assert "tagname: str" in _section(_stub(root, "nodes/__init__.pyi"), "class Text(")
    assert "list_attributes: tuple[str, ...]" in _section(_stub(root, "nodes/__init__.pyi"), "class Labeled:")
    assert "valid_attributes: tuple[str, ...]" in _stub(root, "nodes/leaves.pyi")
    warned = {d.symbol for r in report.results for d in r.warnings if "Final dropped" in d.message}
    assert "drawlib.nodes.Element.valid_attributes" in warned and "drawlib.nodes.Text.tagname" in warned
    assert "drawlib.nodes.Element.unique" not in warned


def test_callable_instance_decorators(corpus, source_only):
    """``@effect``, an instance whose ``__call__`` returns ``EffectFunction[P]``, stays on the def, as does a
    function returning it; ``@history`` returns a plain Protocol, which the name takes."""
    for _, root in (corpus, source_only):
        stub = _stub(root, "effect_presets.pyi")
        assert "effect: Final[EffectPresets]" in stub, stub
        assert "@effect\ndef fire(element: Element, *, animate: bool = True, seed: int = 0) -> None: ..." in stub
        assert "@styled\ndef glow(element: Element, *, radius: float = 1.0) -> None: ..." in stub
        assert "smoke: Undoable" in stub and "def smoke" not in stub
