# Check in CI

Stubs that no longer match the source are worse than none. `stubpy check` regenerates in memory, compares with the
files on disk and exits 1 when one is stale, so CI or a pre-commit hook can stop the change.

```python
import os
import tempfile
from pathlib import Path

import stubpy

LESSON = Path.cwd()  # run from the lesson folder, which holds assets/
os.chdir(tempfile.mkdtemp(prefix="stubpy-lesson-"))


def write(path, text):
    """Write *text* to the file *path*, making its folders first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")
```

Right after generating, the stubs are current.

```python
write("clock.py", "def now(utc: bool = False) -> float: ...\n")
stubpy.generate("clock.py", "stubs")
report = stubpy.check("clock.py", "stubs")
print(report.summary(), "| ok:", report.ok)
```

```text
Checked 1 stub: 0 stale, 0 failed. | ok: True
```

Change the source without regenerating, and `check` reports the stale stub. On the command line,
`stubpy check --diff` also prints what changed, and the exit code is 1.

```python
write("clock.py", "def now(utc: bool = False, tz: str = 'UTC') -> float: ...\n")
report = stubpy.check("clock.py", "stubs")
print(report.summary(), "| ok:", report.ok)
print("stale:", [Path(path).name for path in report.stale])
```

```text
Checked 1 stub: 1 stale, 0 failed. | ok: False
stale: ['clock.pyi']
```

In a repository, run it as a pre-commit hook. This lesson's
[assets/pre-commit-config.yaml](assets/pre-commit-config.yaml) holds the configuration:

```python
print((LESSON / "assets" / "pre-commit-config.yaml").read_text(encoding="utf-8"))
```

```text
repos:
  - repo: https://github.com/wzjoriv/stubpy
    rev: 1.46.2
    hooks:
      - id: stubpy-check
```

In GitHub Actions, one step: `- run: stubpy check --diff`. The [CI guide](https://wzjoriv.github.io/stubpy/stable/guides/ci.html)
has more, including type-checking the stubs with `--typecheck`.

Next: [Project: a stubbed repository](../04_project_a_stubbed_repository/)
