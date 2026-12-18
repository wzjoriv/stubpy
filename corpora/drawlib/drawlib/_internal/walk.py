"""Walks over chains of segments, annotated with the aliases of the sibling ``structure`` module."""

from .structure import Chain, Joint, Span

__all__ = ["Cursor", "joints", "segments"]


def segments(chain: Chain, span: Span = 0) -> Chain:
    """The segments of *chain* that *span* selects."""
    return chain[span] if isinstance(span, slice) else chain[span:]


def joints(chain: Chain) -> list[Joint]:
    """The end point of every segment in *chain*."""
    return [(float(seg[-2]), float(seg[-1])) for seg in chain if len(seg) >= 2]


class Cursor:
    """A position along a chain."""

    last: Joint | None = None

    def __init__(self, chain: Chain) -> None:
        self.chain = chain
