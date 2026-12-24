"""``union_style`` rewrites (stubpy/emit/typetext/_style.py)."""
import pytest

from stubpy.emit.typetext._style import restyle


@pytest.mark.parametrize(("text", "legacy"), [
    ("Union[str, None]", "Optional[str]"),
    ("Union[None, str]", "Optional[str]"),
    ("typing.Union[str, None]", "typing.Optional[str]"),
    ("list[Union[int, None]]", "list[Optional[int]]"),
    ("Union[int, str, None]", "Union[int, str, None]"),
    ("Union[int, str]", "Union[int, str]"),
])
def test_legacy_writes_a_union_with_none_as_optional(text, legacy):
    """``Union[str, None]`` was kept while ``str | None`` became ``Optional[str]``."""
    assert restyle(text, modern=False) == legacy


def test_modern_still_flattens_both_spellings():
    assert restyle("Union[str, None]", modern=True) == restyle("Optional[str]", modern=True) == "str | None"
