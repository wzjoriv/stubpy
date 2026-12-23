"""Render passes: abstract subclasses leave their base's abstract methods for the concrete passes to define."""
from abc import ABC, ABCMeta, abstractmethod


class Pass(metaclass=ABCMeta):
    """One step of a render pipeline."""

    @abstractmethod
    def run(self, canvas: object) -> bool:
        """Apply the pass to *canvas*; report whether it changed anything."""


class FramePass(Pass):
    """A pass over a whole frame; still abstract."""


class Clear(FramePass):
    """Clear the frame."""

    def run(self, canvas: object) -> bool:
        return True


class Stage(ABC):
    """A pipeline stage."""

    @abstractmethod
    def name(self) -> str: ...


class LateStage(Stage):
    """A stage run last; still abstract."""
