"""A package-level ``list`` bound to a registry's method, whose ``builtins.list[str]`` return is written in
another module: the stub must keep ``builtins.`` here, where ``list`` is that function."""
from ._registry import Registry as _Registry

__all__ = ["list", "names"]

_REGISTRY = _Registry()
list = _REGISTRY.list  # noqa: A001
names = _REGISTRY.names
