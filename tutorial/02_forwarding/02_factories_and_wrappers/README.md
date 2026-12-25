# Factories and wrappers

Forwarding is not only for `super()`. stubpy follows `**kwargs` into a class (`cls(...)`, `Button(...)`), into
another method (`self.method(...)`), and through decorators that keep the wrapped function's signature.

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

A class method that builds the class, a method that calls another one, and a module function that builds a
`Button`.

```python
write("buttons.py", '''class Button:
    def __init__(self, label: str, *, primary: bool = False, size: int = 12):
        self.label = label

    @classmethod
    def ok(cls, **kwargs):
        return cls("OK", **kwargs)

    def copy(self, **kwargs):
        return self._make(**kwargs)

    def _make(self, label: str = "copy", *, primary: bool = False):
        return Button(label, primary=primary)


def button(*args, **kwargs):
    return Button(*args, **kwargs)
''')
```

`ok` gets every keyword of `__init__` except `label`, which it fills itself, and returns a `Button`.
`copy` gets `_make`'s parameters, all keyword-only since only `**kwargs` passes them. `button` gets the whole
signature.

```python
print(stubpy.render("buttons.py").text)
```

```text
class Button:
    label: str

    def __init__(
        self,
        label: str,
        *,
        primary: bool = False,
        size: int = 12,
    ) -> None: ...
    @classmethod
    def ok(cls, *, primary: bool = False, size: int = 12) -> Button: ...
    def copy(self, *, label: str = "copy", primary: bool = False): ...

def button(label: str, *, primary: bool = False, size: int = 12) -> Button: ...
```

A decorator built with `functools.wraps` hands its `*args, **kwargs` to the function it wraps, so the stub of
`resize` is the signature you wrote, not the wrapper's.

```python
write("logs.py", '''import functools


def logged(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        print("calling", fn.__name__)
        return fn(*args, **kwargs)
    return wrapper


@logged
def resize(width: int, height: int = 10) -> None:
    pass
''')
print(stubpy.render("logs.py").text)
```

```text
def logged(fn): ...
def resize(width: int, height: int = 10) -> None: ...
```

Next: [When forwarding stops](../03_when_forwarding_stops/)
