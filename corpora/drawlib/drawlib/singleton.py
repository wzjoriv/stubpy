"""A module-wide instance whose class is deleted after use (numba's ``rtsys = _Runtime()`` then
``del _Runtime``), next to a deleted class nothing refers to."""


class _Registry:
    def __init__(self) -> None:
        self.names: list[str] = []

    def add(self, name: str) -> None:
        self.names.append(name)


class _Scratch:
    pass


registry = _Registry()

del _Registry, _Scratch
