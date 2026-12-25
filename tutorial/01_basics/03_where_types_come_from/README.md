# Where types come from

A stub is only as useful as its types. stubpy takes each one from the best source it has: your annotations first,
then defaults and return values, then (when asked) docstrings.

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

Annotations are copied as written. Without one, a literal default gives the parameter's type, and a function
whose every `return` is a literal or a known call gets a return type. Nothing is guessed beyond that:
`scale` keeps an untyped `value` and no return type.

```python
write("kinds.py", '''def area(width: float, height: float = 1.0) -> float:
    return width * height


def scale(value, factor=2):
    return value * factor


def is_ready(flag=False):
    return True
''')
print(stubpy.render("kinds.py").text)
```

```text
def area(width: float, height: float = 1.0) -> float: ...
def scale(value, factor: int = 2): ...
def is_ready(flag: bool = False) -> bool: ...
```

Attributes take the type of what is stored: a literal, or a parameter with a type. One assigned in several
places gets every type it holds (`last` is `None`, then a `float`). One stored from something stubpy cannot
type is `Any`, as `_started` was in [1.1](../01_first_stub/), where `now()` replaces it.

```python
write("timer.py", '''class Timer:
    def __init__(self, label: str = "timer"):
        self.label = label
        self.ticks = 0
        self.last = None

    def tick(self, now: float):
        self.ticks += 1
        self.last = now
''')
print(stubpy.render("timer.py").text)
```

```text
class Timer:
    label: str
    ticks: int
    last: float | None

    def __init__(self, label: str = "timer") -> None: ...
    def tick(self, now: float) -> None: ...
```

Many libraries document types in docstrings instead of annotations. `infer_types=True` reads NumPy, Google and
Sphinx docstrings for the parameters and returns that have no annotation.

```python
write("parsing.py", '''def parse(text, base=10):
    """Read a number.

    Parameters
    ----------
    text : str
        The text to read.
    base : int, optional
        The number base.

    Returns
    -------
    int
        The number.
    """
    return int(text, base)
''')
print(stubpy.render("parsing.py").text)
print(stubpy.render("parsing.py", config=stubpy.Config(infer_types=True)).text)
```

```text
def parse(text, base: int = 10) -> int: ...

def parse(text: str, base: int = 10) -> int: ...
```

When none of these is enough, annotate the source, or describe the function with a hint
([2.3 When forwarding stops](../../02_forwarding/03_when_forwarding_stops/)).

Next: [Project: stub a small library](../04_project_a_small_library/)
