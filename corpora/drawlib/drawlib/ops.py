"""Star-imports public names and answers others lazily (numpy.char): the stub must import from a binding module."""
from ._internal._opsdef import *  # noqa: F403
from ._internal._opsdef import __all__


def __getattr__(name: str) -> object:
    raise AttributeError(name)
