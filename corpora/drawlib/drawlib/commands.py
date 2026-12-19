"""Module values made by calls and decorators: typed by the callee's return annotation or the runtime value."""
from ._internal._command import (
    Command,
    as_group,
    command,
    constant,
    grid,
    group,
    loose_group,
    option,
    passes_context,
    titled,
    typed_command,
)

__all__ = ["BASE", "Command", "LATTICE", "app", "bundle", "loose", "main", "run", "tool"]

BASE = constant(1.0, 2.0)
LATTICE = grid()


@command
def app(verbose: bool = False) -> None:
    """Made a :class:`Command` by an unannotated decorator."""


@typed_command
def run(verbose: bool = False) -> None:
    """Made a :class:`Command` by an annotated decorator."""


@group(name="main")
@option("--version")
@passes_context
def main(context: object) -> None:
    """Made a :class:`Group` by an annotated factory, under two other decorators."""


@loose_group(name="loose")
@option("--version")
@passes_context
def loose(context: object) -> None:
    """Made a :class:`Group` by an unannotated factory, under two other decorators."""


@as_group
def bundle(context: object) -> None:
    """Made a :class:`Group` by a decorator annotated with the class."""


@titled("tool")
def tool(context: object) -> None:
    """Under a factory annotated with a class rather than a decorator type."""
