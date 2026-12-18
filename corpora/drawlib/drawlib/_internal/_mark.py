"""A class defined in a private module and re-exported by a public sibling module, not by its package."""


class Mark:
    """A placed mark."""


def place(*, mark: Mark | None = None) -> None:
    """Place *mark*."""
