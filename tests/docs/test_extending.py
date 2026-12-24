"""The examples of docs/guides/extending.rst run and print what the page shows."""
import contextlib
import doctest
import io
import re
import sys
import textwrap
from pathlib import Path

import pytest

import stubpy
from stubpy.emit.annotations.registry import ANNOTATION_HANDLERS
from stubpy.extend import Stage, StubContext
from stubpy.state.hooks import FORWARD_RESOLVERS, STUB_HOOKS

PAGE = Path(__file__).resolve().parents[2] / "docs" / "guides" / "extending.rst"
_BLOCK = re.compile(r"^\.\. code-block:: (python|pycon)\n\n((?:(?:   .*)?\n)+)", re.M)
_FILE = re.compile(r"^# (\w+\.py)$", re.M)


def _blocks() -> list[str]:
    return [textwrap.dedent(m.group(2)).strip("\n") + "\n" for m in _BLOCK.finditer(PAGE.read_text(encoding="utf-8"))]


BLOCKS = _blocks()


def _block(starting: str, after: int = 0) -> int:
    """The index of the first block from *after* whose text starts with *starting*."""
    return next(i for i, b in enumerate(BLOCKS) if i >= after and b.startswith(starting))


def _write_files(block: str, folder: Path) -> None:
    parts = _FILE.split(block)[1:]
    for name, text in zip(parts[::2], parts[1::2], strict=True):
        (folder / name).write_text(text.strip("\n") + "\n", encoding="utf-8")


def _run(block: str) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(block, str(PAGE), "exec"), {"__name__": "__docs__"})  # noqa: S102 - the page's own example
    return out.getvalue()


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """A folder to run the examples in, with stubpy's global registries and sys.modules restored after."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    saved = [list(r) for r in (ANNOTATION_HANDLERS, FORWARD_RESOLVERS, STUB_HOOKS)]
    modules = set(sys.modules)
    yield tmp_path
    for registry, items in zip((ANNOTATION_HANDLERS, FORWARD_RESOLVERS, STUB_HOOKS), saved, strict=True):
        registry[:] = items
    for name in set(sys.modules) - modules:
        del sys.modules[name]


def test_annotation_handler(workdir):
    files = _block("# vlib.py")
    _write_files(BLOCKS[files], workdir)
    assert stubpy.render("service.py").text.strip() == BLOCKS[files + 1].strip()
    script = _block("import stubpy", files)
    assert _run(BLOCKS[script]).strip() == BLOCKS[script + 1].strip()


def test_symbol_table_session():
    session = BLOCKS[_block(">>> ")]
    test = doctest.DocTestParser().get_doctest(session, {}, "extending", str(PAGE), 0)
    runner = doctest.DocTestRunner()
    runner.run(test)
    assert runner.failures == 0 and runner.tries > 3


def test_forward_resolver(workdir):
    _write_files(BLOCKS[_block("# plotting.py")], workdir)
    script = _block("import stubpy\nfrom stubpy.extend import register_forward_resolver")
    assert _run(BLOCKS[script]).strip() == BLOCKS[script + 1].strip()


def test_stub_hook(workdir):
    (workdir / "shapes").mkdir()
    (workdir / "shapes" / "__init__.py").write_text("class Circle: ...\n", encoding="utf-8")
    _run(BLOCKS[_block("import stubpy\nfrom stubpy.extend import register_stub_hook")])
    first = (workdir / "stubs" / "shapes" / "__init__.pyi").read_text(encoding="utf-8").splitlines()[0]
    assert f"starts with ``{first}``" in PAGE.read_text(encoding="utf-8")


def test_diagnostics_call():
    ctx = StubContext()
    block = BLOCKS[_block("from stubpy.extend import Stage")]
    exec(block, {"ctx": ctx, "Stage": Stage})  # noqa: S102 - the page's own example
    assert any("no inner type" in str(d) for d in ctx.diagnostics)
