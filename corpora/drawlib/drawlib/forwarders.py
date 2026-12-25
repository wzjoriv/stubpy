"""A class attribute assigned an instance of a helper whose ``__set_name__`` puts a plain function on the class in
its place: ``get_xlabel = _forward("xaxis", "get_label")``. At run time the class holds the function, which is
stubbed as a method; the source call must not add an attribute of the helper's type too."""
from __future__ import annotations

from typing import Any


class _forward:
    def __init__(self, attr_name: str, method_name: str) -> None:
        self.attr_name = attr_name
        self.method_name = method_name

    def __set_name__(self, owner: type, name: str) -> None:
        attr_name, method_name = self.attr_name, self.method_name

        def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
            return getattr(getattr(self, attr_name), method_name)(*args, **kwargs)

        wrapper.__name__ = name
        setattr(owner, name, wrapper)


class Axis:
    def get_label(self) -> str:
        return ""


class Plot:
    def __init__(self) -> None:
        self.xaxis = Axis()

    get_xlabel = _forward("xaxis", "get_label")
