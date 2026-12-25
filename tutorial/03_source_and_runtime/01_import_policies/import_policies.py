"""
# Import policies

stubpy reads each module's source, and by default also imports it: the source keeps names as written, the running
module knows what decorators and computed values really made. Each symbol takes the better of the two answers.
Importing runs the module's code, so the `imports` setting decides how much may run.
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
# This module prints when it is imported, a decorator adds a class attribute, and `VERSION` is computed.
# `__all__` names its public API.

# %%
write("live.py", '''__all__ = ["Plugin", "VERSION"]

print("live: connecting...")


def register(cls):
    cls.registered = True
    return cls


@register
class Plugin:
    pass


VERSION = ".".join(map(str, (1, 2)))
''')

# %% [markdown]
# With `imports="all"`, the default, the module runs (its message is printed) and the stub knows
# `registered` and the type of `VERSION`.

# %%
print(stubpy.render("live.py", config=stubpy.Config(imports="all")).text)

# %% [markdown]
# With `imports="none"` nothing runs: the stub comes from the source alone, so it does not see what the
# decorator added, and the computed `VERSION` is `Incomplete`, typeshed's marker for "type not known yet".

# %%
print(stubpy.render("live.py", config=stubpy.Config(imports="none")).text)

# %% [markdown]
# Between the two, `imports="stdlib"` imports only the standard library, and `allow_imports` / `deny_imports`
# list the packages that may or may not be imported. On the command line: `--imports none` or `--no-import`.
