"""Error classes, re-exported publicly by ``drawlib.exports``."""
from __future__ import annotations

__all__ = ["RenderError", "LayoutError", "TimeoutError", "pause", "retry"]


class RenderError(Exception):
    """Rendering failed."""


class LayoutError(RenderError):
    """A layout could not be computed."""

    def offending(self) -> str:
        return ""


class TimeoutError(RenderError):  # noqa: A001
    """Rendering ran out of time; shadows the builtin of the same name."""


def retry(attempts: int = 1, *, failure: TimeoutError | None = None) -> None:
    """Annotated with this module's ``TimeoutError``, not the builtin."""


class _Budget:
    """A private class: the stub of this module does not define it."""


def pause(seconds: float = 0.0, *, budget: _Budget | None = None) -> None:
    """Annotated with a private class of this module."""


class _Slot:
    """A private class only a private function names: the stub of this module does not define it."""


def _wait(*, slot: _Slot | None = None) -> None:
    """Private, annotated with a private class no public definition here names."""
