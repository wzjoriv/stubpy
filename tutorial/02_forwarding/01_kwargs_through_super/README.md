# `**kwargs` through `super()`

A subclass often takes `**kwargs` and hands them to its base class. To an editor that signature says nothing.
stubpy follows the call and writes the parameters `**kwargs` stands for into the stub: *back-tracing*.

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

`Circle` adds `radius` and passes everything else to `Shape`.

```python
write("shapes.py", '''class Shape:
    def __init__(self, color: str = "black", width: float = 1.0):
        self.color = color
        self.width = width


class Circle(Shape):
    def __init__(self, radius: float, **kwargs):
        super().__init__(**kwargs)
        self.radius = radius
''')
```

In the stub, `Circle.__init__` lists `color` and `width`. They come after a `*`: `**kwargs` only ever
passes them by keyword, so the stub says so too.

```python
print(stubpy.render("shapes.py").text)
```

```text
class Shape:
    color: str
    width: float

    def __init__(self, color: str = "black", width: float = 1.0) -> None: ...

class Circle(Shape):
    radius: float

    def __init__(
        self,
        radius: float,
        *,
        color: str = "black",
        width: float = 1.0,
    ) -> None: ...
```

It works through any number of levels, and with `*args` too: here `Ring` passes positional arguments on as
well, so its stub keeps them positional.

```python
write("rings.py", '''from shapes import Circle


class Ring(Circle):
    def __init__(self, *args, inner: float = 0.5, **kwargs):
        super().__init__(*args, **kwargs)
        self.inner = inner
''')
print(stubpy.render("rings.py").text)
```

```text
from shapes import Circle

class Ring(Circle):
    inner: float

    def __init__(
        self,
        radius: float,
        *,
        inner: float = 0.5,
        color: str = "black",
        width: float = 1.0,
    ) -> None: ...
```

Back-tracing is on by default. `forward_kwargs=False` writes `**kwargs` as it is in the source.

```python
print(stubpy.render("shapes.py", config=stubpy.Config(forward_kwargs=False)).text)
```

```text
class Shape:
    color: str
    width: float

    def __init__(self, color: str = "black", width: float = 1.0) -> None: ...

class Circle(Shape):
    radius: float

    def __init__(self, radius: float, **kwargs) -> None: ...
```

Next: [Factories and wrappers](../02_factories_and_wrappers/)
