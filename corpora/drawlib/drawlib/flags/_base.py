"""A base class whose double-underscore name keeps it out of the importer's namespace."""


class __switches:
    """Shared behaviour of the option groups."""

    def enable(self, name: str) -> None:
        """Turn *name* on."""
        setattr(self, name, True)
