"""Module values made by calls and decorators: typed by the callee's return annotation or the runtime value."""
from ._internal._command import Command, command, constant, grid, typed_command

__all__ = ["BASE", "Command", "LATTICE", "app", "run"]

BASE = constant(1.0, 2.0)
LATTICE = grid()


@command
def app(verbose: bool = False) -> None:
    """Made a :class:`Command` by an unannotated decorator."""


@typed_command
def run(verbose: bool = False) -> None:
    """Made a :class:`Command` by an annotated decorator."""
