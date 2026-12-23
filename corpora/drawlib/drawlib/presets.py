"""A class built on a base a factory makes inside itself, so no stub can name the base."""


def _preset_base():
    class Base:
        size: int = 4
        LABEL = "preset"

        def scale(self, factor: float) -> float:
            return self.size * factor

    return Base


class Preset(_preset_base()):
    """Its base's annotation, constant and method all exist on it."""

    def name(self) -> str:
        return self.LABEL
