# Project: a stubbed repository

Put the chapter together the way a real project lives: settings in `pyproject.toml`, a hand-edited stub, a source
change that makes the stubs stale, and the check that catches it.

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

The repository: a `[tool.stubpy]` table and a package under `src/`.

```python
write("pyproject.toml", '''[tool.stubpy]
targets = ["src/notes"]
output_dir = "stubs"
''')
write("src/notes/__init__.py", '''class Note:
    def __init__(self, title: str, body: str = ""):
        self.title = title
        self.body = body

    def tags(self):
        return [word for word in self.body.split() if word.startswith("#")]
''')
config = stubpy.load_config()
print(stubpy.generate(config=config).summary())
```

```text
Generated 1 stub, 0 failed.
```

The stub is committed with one hand edit: `tags` returns a `list[str]`.

```python
stub = Path("stubs/notes/__init__.pyi")
write(stub, stub.read_text(encoding="utf-8").replace(
    "    def tags(self): ...\n",
    "    # stubpy: manual begin\n    def tags(self) -> list[str]: ...\n    # stubpy: manual end\n",
))
print(stubpy.check(config=config).summary())
```

```text
Checked 1 stub: 0 stale, 0 failed.
```

A contributor adds a `pinned` flag but forgets the stubs. The check, run in CI, fails.

```python
source = Path("src/notes/__init__.py")
write(source, source.read_text(encoding="utf-8").replace(
    'body: str = ""):', 'body: str = "", pinned: bool = False):'))
report = stubpy.check(config=config)
print(report.summary(), "| ok:", report.ok)
```

```text
Checked 1 stub: 1 stale, 0 failed. | ok: False
```

Regenerating fixes it, and the hand edit survives.

```python
print(stubpy.generate(config=config).summary())
print(stub.read_text(encoding="utf-8"))
```

```text
Generated 1 stub, 0 failed.
class Note:
    title: str
    body: str

    def __init__(self, title: str, body: str = "", pinned: bool = False) -> None: ...
    # stubpy: manual begin
    def tags(self) -> list[str]: ...
    # stubpy: manual end
```

The check passes again.

```python
report = stubpy.check(config=config)
print(report.summary(), "| ok:", report.ok)
```

```text
Checked 1 stub: 0 stale, 0 failed. | ok: True
```

Next: [Cython sources](../../05_advanced/01_cython_sources/)
