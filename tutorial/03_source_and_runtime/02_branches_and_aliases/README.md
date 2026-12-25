# Branches and aliases

A stub is read by type checkers on every Python version and platform, so stubpy keeps what the source says for
each of them instead of what one run happened to see: version branches, `TYPE_CHECKING` imports and type aliases.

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

`blend` is defined differently on Python 3.12 and later, `Decimal` is imported only for type checkers, and
`Number` is an alias the signatures use.

```python
write("colors.py", '''import sys
from typing import TYPE_CHECKING, Union

Number = Union[int, float]


def mix(a: Number, b: Number) -> Number:
    return (a + b) / 2


if sys.version_info >= (3, 12):
    def blend(a: str, b: str, /) -> str: ...
else:
    def blend(a: str, b: str) -> str: ...

if TYPE_CHECKING:
    from decimal import Decimal


def exact(x: "Decimal") -> "Decimal":
    return x
''')
```

Both `blend` branches stay, as typeshed writes them. `Number` stays a named alias (in today's spelling) instead
of being spelled out in every signature, and `Decimal` becomes a plain import, since a stub never runs.

```python
print(stubpy.render("colors.py").text)
```

```text
import sys
from decimal import Decimal
from typing import TypeAlias

Number: TypeAlias = int | float

def mix(a: Number, b: Number) -> Number: ...

if sys.version_info >= (3, 12):
    def blend(a: str, b: str, /) -> str: ...
else:
    def blend(a: str, b: str) -> str: ...

def exact(x: Decimal) -> Decimal: ...
```

Next: [Project: stub code you cannot run](../03_project_stub_without_running_code/)
