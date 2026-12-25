# Cython sources

A compiled extension tells Python little about itself: often no parameter names, no types, no return type.
When its Cython source is at hand, stubpy reads the `.pyx` instead, with no compiler and no build.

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

A package with one Cython module that was never built: an enum, a C function, a typed `def`, a `cpdef` and a
class with C fields.

```python
write("fastgeo/__init__.py", "")
write("fastgeo/_core.pyx", '''cpdef enum Units:
    MM = 0
    INCH = 1

cdef double _round(double x):
    return x

def scale(double x, int factor=2, bint absolute=False, *, Units units=Units.MM):
    """Multiply x by factor."""
    return x * factor

cpdef double area(double w, double h=1.0) nogil:
    return w * h

cdef class Box:
    cdef public double width
    cdef readonly int count
''')
```

`generate` on the folder stubs the `.pyx` like any module. C types become Python ones (`double` to `float`,
`bint` to `bool`), the `cpdef enum` becomes an `IntEnum`, and `cdef public` and `readonly` fields become
properties. The `cdef` function is invisible from Python, so it is left out.

```python
report = stubpy.generate("fastgeo", "stubs")
print(report.summary())
print(Path("stubs/fastgeo/_core.pyi").read_text(encoding="utf-8"))
```

```text
Generated 2 stubs, 0 failed.
from enum import IntEnum
from typing import Any

class Units(IntEnum):
    MM = 0
    INCH = 1

MM: Units
INCH: Units

class Box:
    @property
    def width(self) -> float: ...
    @width.setter
    def width(self, value: Any) -> None: ...
    @property
    def count(self) -> int: ...

def scale(
    x: float,
    factor: int = 2,
    absolute: bool = False,
    *,
    units: Units = Units.MM,
): ...
def area(w: float, h: float = 1.0) -> float: ...
```

`scale` has no return type: the source does not declare one and `x * factor` is not plain enough to infer. Once
the extension is built and importable, stubpy imports it instead and still reads the `.pyx` for what the build
lacks. See [Stub compiled modules](https://wzjoriv.github.io/stubpy/stable/guides/compiled.html) for pybind11,
nanobind and the C API.

Next: [Docstrings for native code](../02_docstrings_for_native_code/)
