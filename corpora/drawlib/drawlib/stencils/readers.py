"""Public classes built on a sibling's private bases, reached through ``from . import``."""
from __future__ import annotations

from . import frames


class FrameReader(frames._FrameReader):
    def writer(self) -> frames._FrameWriter:
        return frames._FrameWriter()
