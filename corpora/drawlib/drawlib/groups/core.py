"""The public module defining :class:`Group`; its package re-exports it."""


class Group:
    """A group of marks."""


def gather(*, group: Group | None = None) -> None:
    """Gather *group*."""
