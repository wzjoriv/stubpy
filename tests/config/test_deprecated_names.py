"""Names deprecated in 1.28.0: each old config key, Config keyword and attribute warns and still works."""
from __future__ import annotations

import re

import pytest

from stubpy.config import Config, StubpyDeprecationWarning, load_config

RENAMES = [
    ("resolve_kwargs", "forward_kwargs", False),
    ("resolve_args", "forward_args", False),
    ("forwarded_docs", "forward_docs", False),
    ("forwarded_docs_limit", "forward_docs_limit", 3),
    ("inherit_types", "types_from_base", False),
]


def _message(old: str, new: str) -> str:
    return re.escape(f"'{old}' is deprecated, use '{new}'; it will be removed in 1.30.0")


@pytest.mark.parametrize("old, new, value", RENAMES)
class TestRenamedOption:
    def test_keyword_warns_and_works(self, old, new, value):
        with pytest.warns(DeprecationWarning, match=_message(old, new)):
            cfg = Config(**{old: value})
        assert getattr(cfg, new) == value

    def test_replace_warns_and_works(self, old, new, value):
        with pytest.warns(StubpyDeprecationWarning):
            assert getattr(Config().replace(**{old: value}), new) == value

    def test_attribute_warns_and_reads_the_new_field(self, old, new, value):
        cfg = Config(**{new: value})
        with pytest.warns(DeprecationWarning, match=_message(old, new)):
            assert getattr(cfg, old) == value

    def test_config_key_warns_and_works(self, old, new, value, tmp_path):
        text = str(value).lower() if isinstance(value, bool) else str(value)
        (tmp_path / "stubpy.toml").write_text(f"{old} = {text}\n")
        with pytest.warns(DeprecationWarning, match=_message(old, new)):
            cfg = load_config(tmp_path)
        assert getattr(cfg, new) == value

    def test_dashed_key_warns(self, old, new, value):
        with pytest.warns(DeprecationWarning, match="is deprecated"):
            assert getattr(Config.from_dict({old.replace("_", "-"): value}), new) == value

    def test_new_name_is_silent(self, old, new, value, recwarn):
        assert getattr(Config(**{new: value}), new) == value
        assert getattr(Config.from_dict({new: value}), new) == value
        assert not [w for w in recwarn if issubclass(w.category, DeprecationWarning)]

    def test_both_names_is_an_error(self, old, new, value):
        with pytest.raises(TypeError, match=f"'{old}' and '{new}' cannot both be given"):
            Config(**{old: value, new: value})
        with pytest.raises(ValueError, match="cannot both be given"):
            Config.from_dict({old: value, new: value})


class TestAllowImports:
    def test_allow_imports_is_stdlib_plus_names(self):
        policy = Config(allow_imports=["mypkg"]).import_policy
        assert policy.allows("json") and policy.allows("mypkg.core") and not policy.allows("numpy")

    def test_none_still_imports_nothing(self):
        cfg = Config(imports="none", allow_imports=["mypkg"])
        assert not cfg.may_import and not cfg.import_policy.allows("mypkg")

    def test_default_is_empty(self):
        assert Config().allow_imports == () and Config().import_policy.unrestricted

    def test_bad_name(self):
        with pytest.raises(TypeError, match="allow_imports"):
            Config(allow_imports=["not valid"])

    def test_imports_list_keyword_warns_and_moves(self):
        with pytest.warns(DeprecationWarning, match=_message("imports = [...]", "allow_imports")):
            cfg = Config(imports=["mypkg"])
        assert cfg.allow_imports == ("mypkg",) and cfg.imports == "all"

    def test_imports_list_key_warns_and_moves(self, tmp_path):
        (tmp_path / "stubpy.toml").write_text('imports = ["mypkg"]\n')
        with pytest.warns(DeprecationWarning, match="'imports = \\[...\\]' is deprecated, use 'allow_imports'"):
            cfg = load_config(tmp_path)
        assert cfg.allow_imports == ("mypkg",)

    def test_allow_imports_key(self, tmp_path, recwarn):
        (tmp_path / "stubpy.toml").write_text('allow_imports = ["mypkg"]\n')
        assert load_config(tmp_path).allow_imports == ("mypkg",)
        assert not [w for w in recwarn if issubclass(w.category, DeprecationWarning)]

    def test_imports_list_and_allow_imports_is_an_error(self):
        with pytest.raises(TypeError, match="cannot both be given; use only 'allow_imports'"):
            Config(imports=["a"], allow_imports=["b"])
        with pytest.raises(ValueError, match="cannot both be given"):
            Config.from_dict({"imports": ["a"], "allow_imports": ["b"]})

    def test_imports_string_is_silent(self, recwarn):
        assert Config(imports="stdlib").imports == "stdlib"
        assert not [w for w in recwarn if issubclass(w.category, DeprecationWarning)]
