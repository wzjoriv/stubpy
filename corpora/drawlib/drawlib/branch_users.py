"""Imports names that ``branch_exports`` binds only in version branches."""
from __future__ import annotations

from .branch_exports import CapsuleType, deprecated


@deprecated("use open_capsule")
def read_capsule(capsule: CapsuleType) -> int:
    """Read *capsule*."""
    return 0
