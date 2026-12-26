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
