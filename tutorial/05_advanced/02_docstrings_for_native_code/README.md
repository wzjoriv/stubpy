# Docstrings for native code

Some projects write the stub of a compiled module by hand. The stub then has no docstrings, so editors show
nothing on hover, and it drifts from the module as both change. `stubpy docstrings` keeps it in step.

```python
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import stubpy

os.chdir(tempfile.mkdtemp(prefix="stubpy-lesson-"))
sys.path.insert(0, os.getcwd())


def write(path, text):
    """Write *text* to the file *path*, making its folders first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")
```

A module with docstrings, standing in for a built extension, and the stub written for it by hand.

```python
write("audio/__init__.py", "")
write("audio/_native.py", '''def smooth(samples, width=3):
    """Average each sample with its neighbours."""
    return samples


def peak(samples):
    """Return the largest sample."""
    return max(samples)
''')
write("audio/_native.pyi", '''def smooth(samples: list[float], width: int = 3) -> list[float]: ...
def peak(samples: list[float]) -> float: ...
''')
```

`sync_docstrings` imports the module next to the stub and writes each runtime docstring into the file. Every other byte of
the stub stays as written, types included.

```python
synced = stubpy.sync_docstrings("audio/_native.pyi")
print(synced.text)
```

```text
def smooth(samples: list[float], width: int = 3) -> list[float]:
    """Average each sample with its neighbours."""

def peak(samples: list[float]) -> float:
    """Return the largest sample."""
```

Later the module gains a function the stub does not have. `stubpy docstrings verify` reports the missing name and
exits with 1, so CI catches the drift. For a compiled module it also compares parameter lists, and
`stubpy docstrings check` catches docstrings that went out of date.

```python
with open("audio/_native.py", "a", encoding="utf-8") as module:
    module.write('''

def trough(samples):
    """Return the smallest sample."""
    return min(samples)
''')
result = subprocess.run([sys.executable, "-m", "stubpy", "docstrings", "verify", "audio/_native.pyi"],
                        capture_output=True, text=True)
print(result.stdout.replace(os.sep, "/").rstrip())
print("exit code:", result.returncode)
```

```text
differs audio/_native.pyi:
    missing from stub: trough
Verified 1 stub: 1 differ, 0 failed.
exit code: 1
```

Next: [Custom annotations](../03_custom_annotations/)
