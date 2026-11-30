"""A registry instance whose bound methods the module re-exports as functions (svgwriter's formats)."""
from ._internal._registry import Registry


class Format:
    pass


class _FormatRegistry(Registry[Format]):
    """Binds the registry's ``T`` to ``Format``: the re-exported ``get`` returns ``Format``."""


_FORMATS = _FormatRegistry()
list = _FORMATS.list  # noqa: A001
get = _FORMATS.get
