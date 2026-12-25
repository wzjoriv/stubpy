# Configure in `pyproject.toml`

A project runs stubpy the same way every time, so the settings belong in `pyproject.toml`, under `[tool.stubpy]`.
Then `stubpy` and `stubpy check` need no arguments, and command-line flags still override any key.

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

A project with its package under `src/`, and a `[tool.stubpy]` table: what to stub, where to write, and one
option, keeping private names.

```python
write("pyproject.toml", '''[project]
name = "mypkg"

[tool.stubpy]
targets = ["src/mypkg"]
output_dir = "stubs"
include_private = true
''')
write("src/mypkg/__init__.py", '''def api(x: int) -> int:
    return _helper(x)


def _helper(x: int) -> int:
    return x * 2
''')
```

`load_config` finds the nearest `pyproject.toml` and returns a `Config`. Paths in it are relative to that file.

```python
config = stubpy.load_config()
print("targets:", [Path(target).relative_to(Path.cwd().resolve()).as_posix() for target in config.targets])
print("output_dir:", Path(config.output_dir).relative_to(Path.cwd().resolve()).as_posix())
print("include_private:", config.include_private)
```

```text
targets: ['src/mypkg']
output_dir: stubs
include_private: True
```

`generate(config=config)` is what a bare `stubpy` runs. `_helper` is in the stub because of `include_private`.

```python
print(stubpy.generate(config=config).summary())
print(Path("stubs/mypkg/__init__.pyi").read_text(encoding="utf-8"))
```

```text
Generated 1 stub, 0 failed.
def api(x: int) -> int: ...
def _helper(x: int) -> int: ...
```

Every key is listed in the [configuration reference](https://wzjoriv.github.io/stubpy/stable/reference/config.html).

Next: [Keep your edits](../02_keep_your_edits/)
