"""The shared text of deprecation warnings and the old-or-new keyword helper."""
import pytest

from stubpy._deprecated import REMOVED_IN, StubpyDeprecationWarning, message, renamed_kwarg


def test_message_names_the_new_spelling_and_the_release():
    assert message("'a'", "'b'") == f"'a' is deprecated and will be removed in stubpy {REMOVED_IN}; use 'b'"
    assert REMOVED_IN == "1.23.0"


def test_old_value_warns_and_is_returned():
    with pytest.warns(StubpyDeprecationWarning, match="'old' is deprecated.*use 'new'"):
        assert renamed_kwarg("old", 1, "new", None) == 1


def test_new_value_alone_is_silent(recwarn):
    assert renamed_kwarg("old", None, "new", 2) == 2
    assert not recwarn


def test_both_given_is_an_error():
    with pytest.raises(TypeError, match="'old' and 'new' cannot both be given"):
        renamed_kwarg("old", 1, "new", 2)
