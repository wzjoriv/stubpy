"""
The stubs generated for the test corpora type-check under mypy, apart from a short list of known source-level errors.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

import stubpy
from stubpy import Config

pytestmark = pytest.mark.skipif(importlib.util.find_spec("mypy") is None, reason="mypy is not installed")

CORPORA = Path(__file__).resolve().parents[3] / "corpora"
RASTER = CORPORA / "rasterlib" / "rasterlib"
OLDEST = "3.10"
ERROR = re.compile(r"^(?P<path>.+?):\d+: error: .*\[(?P<code>[\w-]+)\]$")

_COMPOSE = "the mixin's receiver is annotated with a subclass, exactly as in the source"
_INPLACE = "the in-place operator returns a narrower type than the operator it overrides, exactly as in the source"
KNOWN = {
    ("misc", "drawlib/elements/_compose.pyi"): _COMPOSE,
    ("misc", "drawlib/elements/container.pyi"): _INPLACE,
    ("override", "drawlib/elements/container.pyi"): _INPLACE,
    ("misc", "drawlib/elements/shapes/_path.pyi"): _INPLACE,
    ("override", "drawlib/elements/shapes/_path.pyi"): _INPLACE,
    ("overload-overlap", "drawlib/elements/shapes/_path.pyi"): "the source's overloads of __add__ overlap",
    ("misc", "drawlib/transform.pyi"): _INPLACE,
    ("misc", "drawlib/runtime.pyi"): "the proxy's read-only __class__ overrides a settable one; the source's ignore is on "
                                     "the def line, mypy reports the decorator line",
    ("assignment", "drawlib/engines/__init__.pyi"): "source-only keeps both star imports of a runtime-flag branch, as "
                                                    "mypy reads the source; import mode keeps the one that ran",
    ("override", "rasterlib/raster/rasterizer.pyi"): "the subclass widens the compiled base's fill(rule) from int to str, as in the source",
}


def _built(stem: str) -> bool:
    return any((RASTER / f"{stem}{s}").is_file() for s in importlib.machinery.EXTENSION_SUFFIXES)


def _errors(root: Path, version: str | None) -> set[tuple[str, str]]:
    """Run mypy over the stubs in *root*; return the ``(code, file)`` of each error."""
    args = [sys.executable, "-m", "mypy", ".", "--ignore-missing-imports", "--no-error-summary",
            "--cache-dir", str(root.parent / "mypy-cache")]
    if version:
        args += ["--python-version", version]
    run = subprocess.run(args, cwd=root, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    assert run.returncode in (0, 1), run.stderr + run.stdout
    found = (ERROR.match(line) for line in run.stdout.splitlines())
    return {(m["code"], m["path"].replace("\\", "/")) for m in found if m}


@pytest.fixture(scope="module")
def stubs(tmp_path_factory) -> dict[str, Path]:
    """Generate each corpus once: drawlib with and without importing it, and rasterlib where it is built."""
    roots = {}
    for name, config in (("drawlib", Config()), ("drawlib-source", Config(imports="none"))):
        roots[name] = tmp_path_factory.mktemp(name)
        stubpy.generate(str(CORPORA / "drawlib"), str(roots[name]), config=config)
    if _built("_scanline"):
        roots["rasterlib"] = tmp_path_factory.mktemp("rasterlib")
        stubpy.generate(RASTER, roots["rasterlib"])
    return roots


@pytest.mark.parametrize("version", [None, OLDEST], ids=["current", OLDEST])
@pytest.mark.parametrize("corpus", ["drawlib", "drawlib-source", "rasterlib"])
def test_corpus_stubs_type_check(stubs, corpus, version):
    if corpus not in stubs:
        pytest.skip("rasterlib is not built for this interpreter")
    new = _errors(stubs[corpus], version) - KNOWN.keys()
    assert not new, sorted(new)


_USAGE = """\
from drawlib.effects import Element, fire, registry, sepia

fire(Element(), strength=2.0)
sepia(Element(), strength=2.0)


@registry(name="flat")
def flat() -> None: ...
"""


_PRESET_CALLS = """
from drawlib.effect_presets import fire, glow, smoke
from drawlib.effects import Element

fire(Element(), animate=False)
fire(Element(), seed=2)
glow(Element(), radius=2.0)
smoke(Element())
smoke.undo()
x: str = fire.preview() + glow.preview()
fire(Element(), colour=1)  # E: call-arg
glow(Element(), seed=1)  # E: call-arg
fire.undo()  # E: attr-defined
"""


_CALLERS = """
from drawlib.charting import Bar
from drawlib.chart_kinds import Area, Line

Bar(data=1, width=2.0)
Bar(1)
Line([1.0], smooth=True)
Area()
Bar(1, width="x")  # E: arg-type
Bar()  # E: call-arg
Line(points=[1.0], colour=1)  # E: call-arg
"""


_PRIVATE_USES = """\
from drawlib._internal._plugins import PluginRegistry
from drawlib.renderers import RENDERERS


class Mine(PluginRegistry):
    def setup(self) -> None:
        self._add_builtin("x", print)


RENDERERS._add_builtin("y", print)
PluginRegistry("k")._clear()
PluginRegistry("k")._unused()  # E: attr-defined
"""


def _snippet_errors(root: Path, snippet: str) -> set[tuple[int, str]]:
    """Run mypy on *snippet* beside the stubs in *root*; return the ``(line, code)`` of each error."""
    (root / "snippet.py").write_text(snippet, encoding="utf-8")
    try:
        run = subprocess.run([sys.executable, "-m", "mypy", "snippet.py", "--no-error-summary", "--cache-dir",
                              str(root.parent / "mypy-cache-snippet")],
                             cwd=root, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    finally:
        (root / "snippet.py").unlink()
    return {(int(m["line"]), m["code"]) for m in re.finditer(
        r"^snippet\.py:(?P<line>\d+): error: .*\[(?P<code>[\w-]+)\]$", run.stdout, re.MULTILINE)}


@pytest.mark.parametrize("corpus", ["drawlib", "drawlib-source"])
def test_private_members_the_package_reads_type_check(stubs, corpus):
    """The package's own reads of a private member (a subclass's ``self._x``, an instance's ``REG._x``) check
    against the stubs; a member nothing reads stays out."""
    expected = {(n, line.rpartition("# E: ")[2]) for n, line in enumerate(_PRIVATE_USES.splitlines(), 1)
                if "# E: " in line}
    assert _snippet_errors(stubs[corpus], _PRIVATE_USES) == expected


@pytest.mark.parametrize("corpus", ["drawlib", "drawlib-source"])
def test_callers_type_check_against_the_stubs(stubs, corpus):
    """Calls the source allows type-check against the stubs: keywords a decorator adds, a ``__call__`` alias."""
    root = stubs[corpus]
    (root / "use_effects.py").write_text(_USAGE, encoding="utf-8")
    try:
        found = {(code, path) for code, path in _errors(root, None) if path == "use_effects.py"}
    finally:
        (root / "use_effects.py").unlink()
    assert not found, sorted(found)


@pytest.mark.parametrize("snippet", [_CALLERS, _PRESET_CALLS], ids=["dataclass_transform", "instance_decorators"])
@pytest.mark.parametrize("corpus", ["drawlib", "drawlib-source"])
def test_callers_check_against_the_stubs(stubs, corpus, snippet):
    """Against the stubs, a class under a ``dataclass_transform`` decorator gets a field ``__init__``; a def under
    a callable instance or ``ParamSpec``-generic decorator keeps its parameters and gains the result's API."""
    root = stubs[corpus]
    (root / "callers.py").write_text(snippet, encoding="utf-8")
    try:
        run = subprocess.run([sys.executable, "-m", "mypy", "callers.py", "--no-error-summary", "--cache-dir",
                              str(root.parent / "mypy-cache-callers")],
                             cwd=root, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    finally:
        (root / "callers.py").unlink()
    found = {(int(m["line"]), m["code"]) for m in re.finditer(r"^callers\.py:(?P<line>\d+): error: .*\[(?P<code>[\w-]+)\]$",
                                                                  run.stdout, re.MULTILINE)}
    expected = {(n, line.rpartition("# E: ")[2]) for n, line in enumerate(snippet.splitlines(), 1) if "# E: " in line}
    assert found == expected, run.stdout + run.stderr
