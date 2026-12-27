"""An abstract runner whose private step other modules call and subclasses implement."""
from __future__ import annotations

from abc import ABC, abstractmethod


class Runner(ABC):
    def run(self) -> str:
        return self._execute()

    @abstractmethod
    def _execute(self) -> str: ...
