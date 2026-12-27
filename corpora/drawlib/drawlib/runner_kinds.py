"""Implements the private abstract step of Runner, and calls it through the base type."""
from __future__ import annotations

from ._internal._runners import Runner


class ShellRunner(Runner):
    def _execute(self) -> str:
        return "sh"

    def _quiet(self) -> None:
        pass


def step(runner: Runner) -> str:
    return runner._execute()
