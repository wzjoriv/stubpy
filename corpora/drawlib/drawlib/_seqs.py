"""Shared sequence aliases; the ``collections.abc`` module is bound only under a short alias."""
from __future__ import annotations

import collections.abc as cabc

Coords = cabc.Sequence[float]
