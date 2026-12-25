# A whole package

`stubpy.generate` writes the stubs of a whole package into an output folder, one `.pyi` per module, and returns a
report of what it did. The command line is `stubpy src/shapes -o stubs`.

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

A small package: the code lives in private modules, and `__init__.py` re-exports the public names.

```python
write("shapes/__init__.py", '''from ._geometry import area, perimeter
from ._style import Style

__all__ = ["area", "perimeter", "Style"]
''')
write("shapes/_geometry/__init__.py", '''def area(width: float, height: float = 1.0) -> float:
    return width * height


def perimeter(width: float, height: float = 1.0) -> float:
    return 2 * (width + height)
''')
write("shapes/_style.py", '''class Style:
    def __init__(self, fill: str = "black", stroke: float = 1.0):
        self.fill = fill
        self.stroke = stroke
''')
```

`generate` mirrors the package's tree under `stubs/`. The report lists the files written and any problems.

```python
report = stubpy.generate("shapes", "stubs")
print(report.summary())
for path in sorted(report.written):
    print(Path(path).relative_to(Path("stubs").resolve()).as_posix())
```

```text
Generated 3 stubs, 0 failed.
shapes/__init__.pyi
shapes/_geometry/__init__.pyi
shapes/_style.pyi
```

The package's `__init__.pyi` re-exports what `__all__` lists, in the `import x as x` form that tells type
checkers the names are public.

```python
print(Path("stubs/shapes/__init__.pyi").read_text(encoding="utf-8"))
```

```text
from ._geometry import area as area, perimeter as perimeter
from ._style import Style as Style

__all__ = ["area", "perimeter", "Style"]
```

Each module's own stub holds its definitions.

```python
print(Path("stubs/shapes/_style.pyi").read_text(encoding="utf-8"))
```

```text
class Style:
    fill: str
    stroke: float

    def __init__(self, fill: str = "black", stroke: float = 1.0) -> None: ...
```

Run `generate` again whenever the source changes; `stubpy check`
([4.3](../../04_in_a_project/03_check_in_ci/)) tells you when the stubs are out of date.

Next: [Where types come from](../03_where_types_come_from/)
