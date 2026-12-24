"""Names bound only by imports in version branches: pytest's ``compat.deprecated``, Pillow's ``_typing.CapsuleType``."""
from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if sys.version_info >= (3, 13):
    from warnings import deprecated as deprecated
else:
    if TYPE_CHECKING:
        from typing_extensions import deprecated as deprecated
    else:

        def deprecated(msg, /, *, category=None, stacklevel=1):
            def decorator(func):
                return func

            return decorator


if sys.version_info >= (3, 13):
    from types import CapsuleType
else:
    CapsuleType = object
