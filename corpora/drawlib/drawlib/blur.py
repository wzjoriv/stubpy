"""Blur kernels in Cython's pure Python mode: plain Python with Cython installed, compiled when cythonized."""
import cython as cy
from cython import bint
from cython import double as real


def box_blur(pixels: cy.float[:, ::1], radius: cy.int = 1, wrap: cy.bint = False) -> cy.double:
    """Blur ``pixels`` in place with a square kernel; return the kernel weight."""
    side: cy.Py_ssize_t = 2 * radius + 1
    return 1.0 / (side * side)


def gamma(value: cy.double, exponent: cy.float = 2.2) -> cy.double:
    """``value`` raised to ``1 / exponent``."""
    return value ** (1.0 / exponent)


def channel_count(fmt: cy.uchar, raw: cy.p_char = None) -> cy.ulonglong:
    """Channels in the pixel format ``fmt``; ``raw`` is a C buffer only compiled code passes."""
    return fmt & 7


def threshold(value: real, cut: real = 0.5, strict: bint = False) -> bint:
    """True when ``value`` is past ``cut``; names imported from ``cython`` work as the module alias does."""
    return value > cut if strict else value >= cut


class Kernel:
    """A square kernel of one size."""

    size: cy.int

    def __init__(self, size: cy.int, weights: cy.double[:]) -> None:
        self.size = size
        self.weights = weights

    def weight(self, x: cy.int, y: cy.int) -> cy.double:
        """The weight at ``(x, y)``."""
        return 1.0 / (self.size * self.size)


def mix(kernel: Kernel, other: Kernel = None, scale: cy.double = 1.0) -> cy.double:
    """Mix two kernels; Cython lets ``other`` (an extension type) be None."""
    return scale if other is None else scale * kernel.size / other.size
