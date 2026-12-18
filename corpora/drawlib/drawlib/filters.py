"""Byte filters whose class bodies alias methods under other names."""

from __future__ import annotations


class Stage:
    """A step that names its input."""

    def describe(self, label: str) -> str:
        """The step's label."""
        return label


class Filter(Stage):
    """A byte filter, callable as its ``apply``."""

    def apply(self, data: bytes) -> bytes:
        """Return *data* filtered."""
        return data

    @staticmethod
    def identity(data: bytes) -> bytes:
        """Return *data* unchanged."""
        return data

    @classmethod
    def build(cls, level: int) -> Filter:
        """A filter at *level*."""
        return cls()

    __call__ = apply
    run = apply
    passthrough = identity
    create = build
    name = Stage.describe
