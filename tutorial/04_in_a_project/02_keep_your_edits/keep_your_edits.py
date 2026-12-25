"""
# Keep your edits

A generated stub is often a starting point: you narrow a type or add what the source cannot say. Marker comments
tell stubpy which lines are yours, so regenerating keeps them.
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
# Generate the stub of a small client.

# %%
write("client.py", '''class Client:
    def __init__(self, host: str, port: int = 80):
        self.host = host

    def get(self, path):
        return b""
''')
stubpy.generate("client.py", "stubs")
stub = Path("stubs/client.pyi")
print(stub.read_text(encoding="utf-8"))

# %% [markdown]
# stubpy saw `return b""` and wrote `-> bytes`, but the real client also returns `None` and takes a `str`. Write
# your own `get` between `# stubpy: manual begin` and `# stubpy: manual end`.

# %%
write(stub, stub.read_text(encoding="utf-8").replace(
    "    def get(self, path) -> bytes: ...\n",
    "    # stubpy: manual begin\n"
    "    def get(self, path: str) -> bytes | None: ...\n"
    "    # stubpy: manual end\n",
))

# %% [markdown]
# Now the source gains a `close` method. Regenerate: the new method appears, and your `get` replaces the generated
# one, in its place.

# %%
write("client.py", Path("client.py").read_text(encoding="utf-8") + '''
    def close(self) -> None:
        pass
''')
stubpy.generate("client.py", "stubs")
print(stub.read_text(encoding="utf-8"))

# %% [markdown]
# The opposite also works: mark generated regions in a stub you own, and only they are refreshed. The
# [merge guide](https://wzjoriv.github.io/stubpy/stable/guides/merge.html) has both kinds and the rules.
