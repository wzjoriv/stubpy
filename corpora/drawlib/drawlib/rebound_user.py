"""Star-imports :mod:`drawlib.rebound`, so its ``bool`` is that module's class (numpy's numeric:
``from .numerictypes import *``); the types stubpy infers from defaults still mean the builtin."""
from drawlib.rebound import *  # noqa: F403


def zeros_like(shape, subok=True, order="K"):
    return shape


level = False
