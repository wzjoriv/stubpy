"""Helpers ``.base`` imports and the package star-imports again; ``solid`` is untyped and only ``__all__`` of the
package lists it."""


class Switch:
    """A switch."""


def flip(switch: Switch) -> Switch:
    """Flip *switch*."""
    return switch


def _make() -> Switch:
    return Switch()


solid = _make()
