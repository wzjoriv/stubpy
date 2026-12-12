"""The renamed options: isolate_imports, merge and alias_style "legacy", and their deprecated spellings."""
import pytest

from stubpy import Config, load_config
from stubpy.config import Merge

REMOVED = "will be removed in stubpy 1.23.0"


class TestIsolateImports:
    def test_new_name(self, recwarn):
        assert Config(isolate_imports=True).isolate_imports is True
        assert Config.from_dict({"isolate-imports": True}).isolate_imports is True
        assert not recwarn

    def test_old_keyword_warns_and_works(self):
        with pytest.warns(DeprecationWarning, match=f"'isolate' is deprecated and {REMOVED}; use 'isolate_imports'"):
            assert Config(isolate=True).isolate_imports is True

    def test_old_key_warns_and_works(self, tmp_path):
        (tmp_path / "stubpy.toml").write_text("isolate = true\n")
        with pytest.warns(DeprecationWarning, match="'isolate' is deprecated"):
            assert load_config(tmp_path).isolate_imports is True

    def test_replace_old_name(self):
        with pytest.warns(DeprecationWarning, match="'isolate' is deprecated"):
            assert Config().replace(isolate=True).isolate_imports is True

    def test_both_is_an_error(self):
        with pytest.raises(TypeError, match="'isolate' and 'isolate_imports' cannot both be given"):
            Config(isolate=True, isolate_imports=True)
        with pytest.raises(ValueError, match="'isolate' and 'isolate_imports' cannot both be given"):
            Config.from_dict({"isolate": True, "isolate_imports": True})

    def test_old_value_is_still_checked(self):
        with pytest.warns(DeprecationWarning), pytest.raises(TypeError, match="isolate_imports must be a bool"):
            Config(isolate=1)


class TestMerge:
    def test_new_name(self, recwarn):
        assert Config().merge is Merge.AUTO
        assert Config(merge="never").merge == "never"
        assert Config.from_dict({"merge": "always"}).merge == "always"
        assert not recwarn

    @pytest.mark.parametrize("old, new", [(True, "always"), (False, "never"), ("auto", "auto")])
    def test_old_keyword_warns_and_maps(self, old, new):
        with pytest.warns(DeprecationWarning, match=f"'incremental' is deprecated and {REMOVED}; use 'merge'"):
            assert Config(incremental=old).merge == new

    @pytest.mark.parametrize("old, new", [("true", "always"), ("false", "never"), ('"auto"', "auto")])
    def test_old_key_warns_and_maps(self, tmp_path, old, new):
        (tmp_path / "pyproject.toml").write_text(f"[tool.stubpy]\nincremental = {old}\n")
        with pytest.warns(DeprecationWarning, match="'incremental' is deprecated"):
            assert load_config(tmp_path).merge == new

    def test_replace_old_name(self):
        with pytest.warns(DeprecationWarning, match="'incremental' is deprecated"):
            assert Config().replace(incremental=False).merge == "never"

    def test_both_is_an_error(self):
        with pytest.raises(TypeError, match="'incremental' and 'merge' cannot both be given"):
            Config(incremental=True, merge="auto")
        with pytest.raises(ValueError, match="'incremental' and 'merge' cannot both be given"):
            Config.from_dict({"incremental": True, "merge": "auto"})

    def test_bad_old_value(self):
        with pytest.warns(DeprecationWarning), pytest.raises(TypeError, match='incremental must be a bool or "auto"'):
            Config(incremental="yes")

    def test_bad_new_value(self):
        with pytest.raises(ValueError, match="Invalid merge"):
            Config(merge="sometimes")


class TestAliasStyleLegacy:
    def test_new_value(self, recwarn):
        assert Config(alias_style="legacy").alias_style == "legacy"
        assert Config().alias_style == "legacy"
        assert not recwarn

    def test_old_value_warns_and_works(self):
        with pytest.warns(DeprecationWarning, match=f"alias_style 'compatible' is deprecated and {REMOVED}; use 'legacy'"):
            assert Config(alias_style="compatible").alias_style == "legacy"

    def test_old_value_in_a_file(self, tmp_path):
        (tmp_path / "stubpy.toml").write_text('alias_style = "compatible"\n')
        with pytest.warns(DeprecationWarning, match="alias_style 'compatible' is deprecated"):
            assert load_config(tmp_path).alias_style == "legacy"


class TestDeprecatedReads:
    def test_isolate(self):
        with pytest.warns(DeprecationWarning, match=f"Config.isolate is deprecated and {REMOVED}; use Config.isolate_imports"):
            assert Config(isolate_imports=True).isolate is True

    @pytest.mark.parametrize("merge, old", [("always", True), ("never", False), ("auto", "auto")])
    def test_incremental(self, merge, old):
        with pytest.warns(DeprecationWarning, match=f"Config.incremental is deprecated and {REMOVED}; use Config.merge"):
            assert Config(merge=merge).incremental == old

    def test_compatible_member_is_an_alias(self):
        from stubpy.config import AliasStyle

        assert AliasStyle.COMPATIBLE is AliasStyle.LEGACY
