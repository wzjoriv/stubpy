"""``_pattern.pyx`` in Cython's pure Python mode, as an in-place build leaves it next to ``_pattern.<abi>.pyd``.

Its ``cython.cimports`` line only resolves when compiled, so the file does not run as plain Python.
"""
import cython
import numpy as np
from cython.cimports.rasterlib.scanline_core import SVGR_PATTERN_OPENMP, svgr_pattern_threads

HAVE_OPENMP = bool(SVGR_PATTERN_OPENMP)


def set_num_threads(n: cython.int) -> None:
    """Set the OpenMP thread count (no-op without OpenMP)."""
    if n > 0:
        svgr_pattern_threads(n)


def pattern_fill(out: cython.float[:, :, ::1], tile: cython.float[:, :, ::1], inv: cython.double[:, ::1],
                 bilinear: cython.bint = True) -> None:
    """Tile ``tile`` across ``out``; ``inv`` maps device pixels to tile pixels."""
    if tile.shape[0] == 0 or tile.shape[1] == 0:
        raise ValueError("tile must not be empty")


@cython.cclass
class PatternTile:
    """A pattern tile image that can be repeated across output buffers."""

    _tile: cython.float[:, :, ::1]

    def __init__(self, tile: cython.float[:, :, ::1]) -> None:
        self._tile = tile

    @property
    def width(self) -> int:
        """Tile width in pixels."""
        return self._tile.shape[1]

    @property
    def height(self) -> int:
        """Tile height in pixels."""
        return self._tile.shape[0]

    @property
    def image(self) -> np.ndarray:
        """The tile pixels."""
        return np.asarray(self._tile)

    def bytes(self) -> bytes:
        """The tile pixels as raw float32 bytes."""
        return np.asarray(self._tile).tobytes()

    def raw(self) -> bytes:
        """Alias of ``bytes()``; its annotation means the builtin, not the method."""
        return self.bytes()

    @cython.ccall
    def fill(self, out: cython.float[:, :, ::1], inv: cython.double[:, ::1], bilinear: cython.bint = True) -> None:
        """Repeat the tile across ``out`` using the device-to-tile map ``inv``."""
        pattern_fill(out, self._tile, inv, bilinear)
