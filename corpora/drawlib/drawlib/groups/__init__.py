"""A package whose ``__init__`` re-exports the class one of its public submodules defines."""
from .core import Group, gather

__all__ = ["Group", "gather"]
