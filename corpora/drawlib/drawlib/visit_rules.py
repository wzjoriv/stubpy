"""Rules registered through the private-protocol decorator: their stubs name _Visitor from its home."""
from __future__ import annotations

from typing import Any

from drawlib._internal._visits import visits


@visits("rename")
def visit_rename(node: Any, **kw: Any) -> str:
    return "rename"
