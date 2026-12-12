"""``output`` became ``output_dir`` on generate and check; the old keyword warns and still works."""
import pytest

import stubpy
from stubpy import Config

CFG = Config(imports="none")


@pytest.fixture
def src(tmp_path):
    path = tmp_path / "mod.py"
    path.write_text("def f(x: int) -> str: ...\n")
    return path


@pytest.mark.parametrize("func", [stubpy.generate, stubpy.check])
def test_output_dir_keyword(func, src, tmp_path, recwarn):
    func(src, output_dir=tmp_path / "stubs", config=CFG)
    assert not recwarn


def test_output_dir_positional(src, tmp_path):
    assert stubpy.generate(src, tmp_path / "stubs", config=CFG).written == [tmp_path / "stubs" / "mod.pyi"]


def test_generate_old_keyword_warns_and_works(src, tmp_path):
    with pytest.warns(DeprecationWarning, match="'output' is deprecated and will be removed in stubpy 1.23.0; use 'output_dir'"):
        report = stubpy.generate(src, output=tmp_path / "stubs", config=CFG)
    assert (tmp_path / "stubs" / "mod.pyi").is_file() and report.ok


def test_check_old_keyword_warns_and_works(src, tmp_path):
    stubpy.generate(src, output_dir=tmp_path / "stubs", config=CFG)
    with pytest.warns(DeprecationWarning, match="'output' is deprecated"):
        assert stubpy.check(src, output=tmp_path / "stubs", config=CFG).ok


@pytest.mark.parametrize("func", [stubpy.generate, stubpy.check])
def test_both_is_an_error(func, src, tmp_path):
    with pytest.raises(TypeError, match="'output' and 'output_dir' cannot both be given"):
        func(src, output=tmp_path / "a", output_dir=tmp_path / "b", config=CFG)
