"""
# When forwarding stops

Back-tracing needs a call it can follow. When the `**kwargs` go somewhere stubpy cannot see, the stub keeps them
as written. Hints, small decorators from `stubpy.hint`, say what the source cannot.
"""

import os
import tempfile
from pathlib import Path

import stubpy

os.chdir(tempfile.mkdtemp(prefix="stubpy-lesson-"))


def write(path, text):
    """Write *text* to the file *path*, making its folders first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")


# %% [markdown]
# `configure` passes its options on as one dictionary, not as `**options`; `send` calls a method it looks up by
# name. Neither call can be followed, so both keep `**kwargs`-style parameters.

# %%
write("client.py", '''def configure(**options):
    _apply(options)


def _apply(options):
    pass


def send(transport, **kwargs):
    return getattr(transport, "send")(**kwargs)
''')
print(stubpy.render("client.py").text)

# %% [markdown]
# `hint.signature` gives a function the signature its callers see, and `hint.returns` gives just its return type.
# `hint.ignore` leaves a public name out of the stub. Hints do nothing at run time.

# %%
write("fast.py", '''from stubpy import hint


def jit(function):
    return function


@jit
@hint.signature("(x: float, y: float = 0.0) -> float")
def blend(*args):
    return args[0]


@hint.returns("list[int]")
def histogram(values, bins=10):
    return []


@hint.ignore
def debug_dump():
    pass
''')
print(stubpy.render("fast.py").text)

# %% [markdown]
# Hints import `stubpy` at run time. To keep it out of your dependencies, the [hints guide](https://wzjoriv.github.io/stubpy/stable/guides/hints.html)
# shows the `TYPE_CHECKING` pattern and the other hints.
