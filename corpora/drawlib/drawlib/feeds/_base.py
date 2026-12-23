"""The base every feed derives from."""


class Filtered:
    """A feed that may skip some of its items."""

    def keep(self, item: object) -> bool:
        return True
