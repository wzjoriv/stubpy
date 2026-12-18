"""Integration tests fail when the last gate replaces a name: by design every emit path binds what it writes."""
from __future__ import annotations

import warnings

import pytest

from stubpy.core._stubtext.unbound import LastGateWarning


@pytest.fixture(autouse=True)
def _last_gate_replaces_nothing():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", LastGateWarning)
        yield
    fired = [str(w.message) for w in caught if issubclass(w.category, LastGateWarning)]
    for w in caught:
        if not issubclass(w.category, LastGateWarning):
            warnings.warn_explicit(w.message, w.category, w.filename, w.lineno)
    assert not fired, f"the last gate replaced names (a stubpy bug): {fired}"
