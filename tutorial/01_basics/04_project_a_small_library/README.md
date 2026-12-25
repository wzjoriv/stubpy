# Project: stub a small library

Put the chapter together: write the stubs of a small inventory library, with its docstrings so editors can show
them, and confirm they match the source.

```python
import os
import tempfile
from pathlib import Path

import stubpy

os.chdir(tempfile.mkdtemp(prefix="stubpy-lesson-"))


def write(path, text):
    """Write *text* to the file *path*, making its folders first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")
```

The library has a dataclass, an enum and a module of functions, re-exported from its `__init__.py`.

```python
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
```

`include_docstrings=True` keeps each docstring in the stub. The dataclass keeps its fields and the enum its
members; `add` gets `count: int` from its default.

```python
config = stubpy.Config(include_docstrings=True)
report = stubpy.generate("inventory", "stubs", config=config)
print(report.summary())
print(Path("stubs/inventory/models.pyi").read_text(encoding="utf-8"))
print(Path("stubs/inventory/store.pyi").read_text(encoding="utf-8"))
```

```text
Generated 3 stubs, 0 failed.
from dataclasses import dataclass
from enum import Enum

class Unit(Enum):
    PIECE = "piece"
    KILOGRAM = "kg"

@dataclass
class Item:
    """One kind of item in stock."""
    name: str
    count: int = 0
    unit: Unit = Unit.PIECE

    def __init__(self, name: str, count: int = 0, unit: Unit = Unit.PIECE) -> None: ...

from .models import Item

def add(item: Item, count: int = 1):
    """Add *count* of *item* to the stock and return the new count."""

def total() -> int:
    """How many items are in stock, all kinds together."""
```

`stubpy.check` regenerates in memory and compares with the files on disk: right after `generate` everything
is current.

```python
print(stubpy.check("inventory", "stubs", config=config).summary())
```

```text
Checked 3 stubs: 0 stale, 0 failed.
```

Next: [`**kwargs` through `super()`](../../02_forwarding/01_kwargs_through_super/)
