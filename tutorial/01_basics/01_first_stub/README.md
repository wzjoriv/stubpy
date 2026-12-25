# Your first stub

A stub (`.pyi` file) lists what a module offers, with its types and none of its code; editors and type checkers
read it. `stubpy.render` builds the stub of one module and returns it, without writing a file.

```python
import os
import tempfile
from pathlib import Path

import stubpy

os.chdir(tempfile.mkdtemp(prefix="stubpy-lesson-"))  # the lesson writes its files in a fresh folder


def write(path, text):
    """Write *text* to the file *path*, making its folders first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")
```

Start with a small module: a function, a constant and a class.

```python
write("clock.py", '''"""A tiny timer."""
import time

DEFAULT_LABEL = "timer"


def now(utc: bool = False) -> float:
    """Seconds since the epoch."""
    return time.time()


class Timer:
    running = False

    def __init__(self, label=DEFAULT_LABEL):
        self.label = label
        self._started = 0.0

    def start(self):
        self.running = True
        self._started = now()

    def elapsed(self) -> float:
        return now() - self._started

    def _reset(self):
        self._started = 0.0
''')
```

`render` returns a result; its `text` is the stub. Bodies become `...`, annotations and defaults stay,
`__init__` and `start` get `-> None`, and the constant and the class attributes get the type of their value.

```python
result = stubpy.render("clock.py")
print(result.text)
```

```text
from typing import Any

DEFAULT_LABEL: str

def now(utc: bool = False) -> float: ...

class Timer:
    running: bool
    label: Any

    def __init__(self, label: str = "timer") -> None: ...
    def start(self) -> None: ...
    def elapsed(self) -> float: ...
```

Two things are missing on purpose: `_reset` and `_started` start with an underscore, so they are private and
left out. `include_private=True` keeps them.

```python
print(stubpy.render("clock.py", config=stubpy.Config(include_private=True)).text)
```

```text
from typing import Any

DEFAULT_LABEL: str

def now(utc: bool = False) -> float: ...

class Timer:
    running: bool
    label: Any
    _started: Any

    def __init__(self, label: str = "timer") -> None: ...
    def start(self) -> None: ...
    def elapsed(self) -> float: ...
    def _reset(self) -> None: ...
```

`self.label` is `Any`: the parameter has no annotation and its default is a name, not a literal, so stubpy
cannot be sure what is stored.
[1.3 Where types come from](../03_where_types_come_from/) shows how to tighten it.
The command line does the same as `render`: `stubpy render clock.py` prints this stub.

```python
print("ok:", result.ok, "| problems:", len(result.errors) + len(result.warnings))
```

```text
ok: True | problems: 0
```

Next: [A whole package](../02_a_whole_package/)
