"""
# Project: stub a small library

Put the chapter together: write the stubs of a small inventory library, with its docstrings so editors can show
them, and confirm they match the source.
"""

import os
import tempfile
from pathlib import Path

import stubpy

os.chdir(tempfile.mkdtemp(prefix="stubpy-lesson-"))


def write(path, text):
    """Write *text* to the file *path*, making its folders first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")


# %% [markdown]
# The library has a dataclass, an enum and a module of functions, re-exported from its `__init__.py`.

# %%
write("inventory/__init__.py", '''"""Track items in stock."""
from .models import Item, Unit
from .store import add, total

__all__ = ["Item", "Unit", "add", "total"]
''')
write("inventory/models.py", '''import enum
from dataclasses import dataclass


class Unit(enum.Enum):
    PIECE = "piece"
    KILOGRAM = "kg"


@dataclass
class Item:
    """One kind of item in stock."""

    name: str
    count: int = 0
    unit: Unit = Unit.PIECE
''')
write("inventory/store.py", '''from .models import Item

_STOCK: dict[str, Item] = {}


def add(item: Item, count=1):
    """Add *count* of *item* to the stock and return the new count."""
    stored = _STOCK.setdefault(item.name, item)
    stored.count += count
    return stored.count


def total() -> int:
    """How many items are in stock, all kinds together."""
    return sum(item.count for item in _STOCK.values())
''')

# %% [markdown]
# `include_docstrings=True` keeps each docstring in the stub. The dataclass keeps its fields and the enum its
# members; `add` gets `count: int` from its default.

# %%
config = stubpy.Config(include_docstrings=True)
report = stubpy.generate("inventory", "stubs", config=config)
print(report.summary())
print(Path("stubs/inventory/models.pyi").read_text(encoding="utf-8"))
print(Path("stubs/inventory/store.pyi").read_text(encoding="utf-8"))

# %% [markdown]
# `stubpy.check` regenerates in memory and compares with the files on disk: right after `generate` everything
# is current.

# %%
print(stubpy.check("inventory", "stubs", config=config).summary())
