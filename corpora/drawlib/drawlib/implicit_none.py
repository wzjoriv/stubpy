"""``None`` defaults under annotations that leave ``None`` out (PEP 484's old implicit Optional, as in the
ANTLR-generated parser sympy ships: ``parent:ParserRuleContext=None``), which type checkers now reject. Imported classes, the standard library's too, are
known not to take ``None`` without importing; an imported alias may hold it and stays as written."""
import datetime
from decimal import Decimal
from typing import Any, Optional

from drawlib.sizing import MaybeSize, Sizing


class Node:
    pass


def attach(node: Node, parent: Node = None, depth: int = None, tag: Optional[str] = None,  # noqa: RUF013
           data: Any = None, label: "str | None" = None) -> None:
    return None


def measure(step: Decimal = None, day: datetime.date = None, sizing: Sizing = None,  # noqa: RUF013
            size: MaybeSize = None) -> None:
    return None
