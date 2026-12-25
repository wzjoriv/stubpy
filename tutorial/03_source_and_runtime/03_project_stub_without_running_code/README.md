# Project: stub code you cannot run

A package whose dependencies are not installed, or whose import connects to a server, can still get stubs. Put the
chapter together: see what happens when an import fails, then generate without importing at all.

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

`weather` imports a library that is not installed, so importing it fails.

```python
write("weather/__init__.py", "from .client import forecast\n")
write("weather/client.py", '''import missing_http_library

API = "https://example.invalid"


def forecast(city: str, days: int = 3) -> list[float]:
    return missing_http_library.get(API, city=city, days=days)
''')
```

With the default policy stubpy tries the import, warns, and falls back to the source, so the stubs are still
written.

```python
report = stubpy.generate("weather", "stubs")
print(report.summary())
for result in report.results:
    for note in result.warnings:
        print("warning:", note.message.split(";")[0])
print(Path("stubs/weather/client.pyi").read_text(encoding="utf-8"))
```

```text
Generated 2 stubs, 0 failed. 2 modules stubbed from source only: import failed.
warning: Import failed, falling back to source analysis: ModuleNotFoundError: No module named 'missing_http_library'
warning: Import failed, falling back to source analysis: weather failed to import: ModuleNotFoundError: No module named 'missing_http_library'
API: str

def forecast(city: str, days: int = 3) -> list[float]: ...
```

When you know a package must not run, say so: `imports="none"` skips the attempt, and with it the warnings.

```python
report = stubpy.generate("weather", "stubs", config=stubpy.Config(imports="none"))
print(report.summary())
print(Path("stubs/weather/client.pyi").read_text(encoding="utf-8"))
```

```text
Generated 2 stubs (2 unchanged), 0 failed.
API: str

def forecast(city: str, days: int = 3) -> list[float]: ...
```

Next: [Configure in `pyproject.toml`](../../04_in_a_project/01_configure_in_pyproject/)
