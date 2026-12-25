"""
# Custom annotations

Some libraries put calls in annotations, such as a validator's `Checked(int)`. That is not a type a stub can
spell, so stubpy cannot copy it. A handler from `stubpy.extend` tells stubpy what to write instead.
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
# A small validator library, and a module that annotates with it.

# %%
write("checks.py", '''class Checked:
    def __init__(self, inner):
        self.inner = inner
''')
write("orders.py", '''from checks import Checked


def place(quantity: Checked(int), price: Checked(float) = 0.0) -> str:
    return "ok"
''')

# %% [markdown]
# Without a handler, `quantity` becomes `Incomplete`. `price` still gets `float` from its default.

# %%
print(stubpy.render("orders.py").text)

# %% [markdown]
# A handler pairs a predicate, which picks the annotation objects, with a function that returns their text.
# `annotation_to_str` renders the type inside, so its imports are tracked too. Here `Checked(int)` becomes the plain
# `int` it checks for.

# %%
from checks import Checked
from stubpy.extend import annotation_to_str, register_annotation_handler


@register_annotation_handler(lambda annotation: isinstance(annotation, Checked))
def checked(annotation, ctx):
    return annotation_to_str(annotation.inner, ctx)


print(stubpy.render("orders.py").text)

# %% [markdown]
# Handlers see live objects, so they apply only when stubpy imports the module. The same namespace also has forward
# resolvers, for `**kwargs` passed to a callable chosen at run time: see
# [Extend stubpy](https://wzjoriv.github.io/stubpy/stable/guides/extending.html).
