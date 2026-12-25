"""
# Project: a stubbed repository

Put the chapter together the way a real project lives: settings in `pyproject.toml`, a hand-edited stub, a source
change that makes the stubs stale, and the check that catches it.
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
# The repository: a `[tool.stubpy]` table and a package under `src/`.

# %%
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

# %% [markdown]
# The stub is committed with one hand edit: `tags` returns a `list[str]`.

# %%
stub = Path("stubs/notes/__init__.pyi")
write(stub, stub.read_text(encoding="utf-8").replace(
    "    def tags(self): ...\n",
    "    # stubpy: manual begin\n    def tags(self) -> list[str]: ...\n    # stubpy: manual end\n",
))
print(stubpy.check(config=config).summary())

# %% [markdown]
# A contributor adds a `pinned` flag but forgets the stubs. The check, run in CI, fails.

# %%
source = Path("src/notes/__init__.py")
write(source, source.read_text(encoding="utf-8").replace(
    'body: str = ""):', 'body: str = "", pinned: bool = False):'))
report = stubpy.check(config=config)
print(report.summary(), "| ok:", report.ok)

# %% [markdown]
# Regenerating fixes it, and the hand edit survives.

# %%
print(stubpy.generate(config=config).summary())
print(stub.read_text(encoding="utf-8"))

# %% [markdown]
# The check passes again.

# %%
report = stubpy.check(config=config)
print(report.summary(), "| ok:", report.ok)
