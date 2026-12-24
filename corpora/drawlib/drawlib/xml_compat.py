"""Re-exports a sibling's module alias, as compatibility modules do."""
from ._xml import ET, parse

__all__ = ["ET", "parse"]
