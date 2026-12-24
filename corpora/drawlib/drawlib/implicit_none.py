"""``None`` defaults under annotations that leave ``None`` out (PEP 484's old implicit Optional, as in the
ANTLR-generated parser sympy ships: ``parent:ParserRuleContext=None``), which type checkers now reject."""
from typing import Any, Optional


class Node:
    pass


def attach(node: Node, parent: Node = None, depth: int = None, tag: Optional[str] = None,  # noqa: RUF013
           data: Any = None, label: "str | None" = None) -> None:
    return None
