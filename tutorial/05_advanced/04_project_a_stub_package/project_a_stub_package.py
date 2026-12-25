"""
# Project: a stub package

The last project stubs a library you do not maintain and ships the stubs as their own distribution, the way
typeshed publishes `types-*` packages. You cannot add hints to its source, so corrections go in manual blocks.
"""

import os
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


# %% [markdown]
# `tinygeo`, an untyped library. Pretend it came from `pip install`: stubpy finds it by its module name.

# %%
write("tinygeo/__init__.py", '''from .points import Point, distance

__all__ = ["Point", "distance"]
''')
write("tinygeo/points.py", '''import math


class Point:
    def __init__(self, x=0.0, y=0.0):
        self.x = x
        self.y = y

    def moved(self, dx, dy):
        return Point(self.x + dx, self.y + dy)


def distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)
''')

# %% [markdown]
# `stub_package` turns each top-level package into a distribution folder named `<package>-stubs`, with a
# `pyproject.toml` and a `py.typed` beside the stubs.

# %%
config = stubpy.Config(stub_package=True)
print(stubpy.generate("tinygeo", "dist-stubs", config=config).summary())
for path in sorted(Path("dist-stubs").rglob("*")):
    if path.is_file():
        print(path.relative_to("dist-stubs").as_posix())

# %% [markdown]
# The defaults typed the parameters of `__init__` and the attributes stored from them, and `moved` returns a
# `Point`. `distance` has no hint at all.

# %%
stub = Path("dist-stubs/tinygeo-stubs/tinygeo-stubs/points.pyi")
print(stub.read_text(encoding="utf-8"))

# %% [markdown]
# Correct `distance` in a manual block, as in [Keep your edits](../../04_in_a_project/02_keep_your_edits/), then
# regenerate, as you would for each new release of the library. The block survives.

# %%
text = stub.read_text(encoding="utf-8")
write(stub, text.replace(
    "def distance(a, b): ...\n",
    "# stubpy: manual begin\ndef distance(a: Point, b: Point) -> float: ...\n# stubpy: manual end\n",
))
stubpy.generate("tinygeo", "dist-stubs", config=config)
print(stub.read_text(encoding="utf-8"))

# %% [markdown]
# `pyproject.toml` names the distribution and takes its version from the installed library, `0` here because
# `tinygeo` is not installed. Build it with `pip wheel --no-deps dist-stubs/tinygeo-stubs`.

# %%
print(Path("dist-stubs/tinygeo-stubs/pyproject.toml").read_text(encoding="utf-8"))
