# devkit notes

The reference for every `[tool.devkit.*]` table: what the tool does, its commands, and a snippet with every key
and its default. The [README](README.md) covers adopting the devkit in a project. A tool is offered only when
its table exists; `python scripts/dev.py doctor` checks the setup and names unknown keys, and the same unknown
keys are a warning in every command.

- [Check](#check)
- [Docs](#docs)
- [Docs translations](#docs-translations)
- [Sphinx extensions](#sphinx-extensions)
- [Build and release](#build-and-release)
- [Licenses](#licenses)
- [Diagrams](#diagrams)
- [Stub](#stub)
- [Tiers](#tiers)
- [Bench](#bench)
- [Version](#version)
- [Notebooks](#notebooks)
- [Logo](#logo)
- [Deps](#deps)
- [Doctor](#doctor)
- [Internals](#internals)
- [Extensions](#extensions)
- [Migration](#migration)

# Check

`python scripts/dev.py check` runs the steps of a project in order and exits 1 when any fails: `ruff check`,
pytest, a Sphinx build with warnings as errors, then the project's own check functions. Every step runs even
when an earlier one failed; the summary names the failures. `--no-docs` skips the docs build. The steps run in
the environment of `dev.py test`: `PYTHONPATH` unset (a stray one loads foreign pytest plugins) unless
`--keep-pythonpath`, and `OMP_NUM_THREADS` from `omp_threads`. A table with nothing to run (no `lint`, `tests`,
`docs`, `hooks` or `*_command`) is a warning. `-q` hides the output of the steps that pass, `-v` prints each
command. A step's command can be replaced (`lint_command`, `tests_command`, `docs_command`): one command as a
list of strings, or a list of commands that run one after another (a string is split like a shell line;
`{python}` and `{venv:NAME}` are filled in). A command that is not found is a usage error (exit 2). The tests
step runs with the `runner` of `[tool.devkit.tiers]` when that table sets one (pytest of this interpreter
otherwise).

```toml
[tool.devkit.check]
lint = ["mypkg", "scripts", "tests"]   # ruff check these paths ([] or absent: no lint step)
tests = ["-q"]                         # pytest arguments (absent: no test step; [] runs pytest bare)
docs = "docs"                          # Sphinx source folder, built with -W (absent: no docs step)
docs_out = "docs/_build/html"          # where the docs check builds
hooks = ["mypkg_tools.i18n:check"]     # own checks: "module:function" returning a list of problems ([] = fine)
omp_threads = 4                        # OMP_NUM_THREADS of the steps (0 or absent: as it is)
lint_command = ["ruff", "check", "."]  # replaces the ruff step (lint paths are then unused)
tests_command = [["{python}", "-m", "pytest", "-q"], "mytool selftest"]   # replaces the pytest step; several run in order
docs_command = ["make", "-C", "docs", "html"]                             # replaces the Sphinx step (skipped by --no-docs)
```

# Docs

`python scripts/dev.py docs` builds the HTML docs with Sphinx after the project's own steps (generated tables,
for example). A failing step is reported and the build goes on with the files as they are. Options: `--clean`
(rebuild every page), `--open` (open the result), `--no-steps` (skip the steps).

```toml
[tool.devkit.docs]
source = "docs"                              # Sphinx source folder
out = "docs/_build/html"                     # HTML output
before = ["mypkg_tools.tables:refresh"]      # "module:function" run first, in order
```

# Docs translations

`python scripts/dev.py docs-i18n ...` translates Sphinx docs with gettext: one `.po` per page and language,
a JSON exchange for translators, reST markup checks, and one HTML tree per language with a language menu.
Needs `sphinx`, `babel` and `docutils`.

- `update [--no-extract]`: run Sphinx's gettext builder, then bring every language's `.po` files in step
  (new texts added, changed ones fuzzy, gone ones dropped; texts the `reuse` hook knows are filled in).
- `status`: translated / fuzzy / total per language.
- `export LANG FILE [--limit N] [--pages GLOB]`: the untranslated and fuzzy texts as JSON for a translator,
  with the glossary and `about`.
- `fill FILE [--replace]`: put `{language: {text: translation}}` back; a translation whose markup differs from
  its text is refused.
- `check [--clear] [--terms] [--pages GLOB]`: every translation keeps its text's reST markup and a usual
  length; `--clear` empties the broken ones so the next export hands them out again; `--terms` also lists the
  project's own texts quoted in other words. Exit 1 when one is broken and not cleared.
- `build [LANG ...] [--clean]`: `<out>/<lang>/` per language and `<out>/index.html`, which opens the language
  chosen before, else the closest to the browser's, else the source language.

The language menu is a Sphinx extension: add `"devkit.docs_i18n.switcher"` to `extensions` in `conf.py`
(`scripts` on `sys.path`). A plain build shows no menu; right-to-left languages get right-to-left pages.
`devkit.docs_i18n:problems` is a ready-made `[tool.devkit.check] hooks` entry.

```toml
[tool.devkit.docs_i18n]
languages = ["de", "ja"]                     # or {de = "Deutsch", ...}, or "module:function" giving either (required)
source = "docs"                              # Sphinx source folder
locales = "docs/locales"                     # <lang>/LC_MESSAGES/<page>.po (Sphinx's locale_dirs)
templates = "docs/_build/gettext"            # Sphinx's gettext output (.pot per page)
out = "docs/_build/i18n"                     # one HTML tree per language
source_language = "en"
skip = ["api/*"]                             # pages (globs) left in the source language
glossary = "terms.json"                      # {lang: {term: translation}}: reviewed wording for translators
reuse = "mypkg_tools.i18n:known"             # "module:function" giving {lang: {text: translation}} known elsewhere
about = "What the project is, for translators."
```

# Sphinx extensions

Loaded by Sphinx itself, not by a `dev.py` command, so they have no `[tool.devkit.*]` table. With `ROOT / "scripts"`
on `sys.path` in `conf.py`, add them to `extensions`; neither imports typer.

`devkit.sphinx_nav` (Furo docs) keeps the sidebar at the same scroll position from page to page and prefetches the
page under the pointer.

`devkit.tutorial_pages` (MyST docs) writes the `README.md` files of the tutorial folder to `docs/tutorial/` when the
build starts (git-ignore that folder; every other file in it is removed), one `index.md` each, with the pictures of
its `outputs/`. Links between lessons become page links, links to other files point at the repository, and a lesson
page (two levels down) gets its number and links to its script and notebook. Link the overview with a `toctree`
entry `tutorial/index`. The repository is the first of `Repository`, `Source`, `Source Code` and `Homepage` (any
case) in `[project.urls]` of the nearest `pyproject.toml` above `conf.py`.

```python
extensions = ["devkit.tutorial_pages"]
tutorial_source = "tutorial"               # folder of the READMEs, from the project root
tutorial_repository = ""                   # repository URL (empty: from pyproject.toml)
tutorial_branch = "main"                   # branch the repository links point at
tutorial_overview_title = "Course overview"
tutorial_skip = ["__pycache__", ".ipynb_checkpoints", "outputs"]   # folder names that are not lessons
tutorial_scripts_first = True              # a lesson's scripts before its notebooks (False: by file name)
tutorial_keep_missing_links = False        # leave a link to a missing file as written (False: its text and a warning)
```

A project's tests get the same pages without a build: `devkit.tutorial_pages.course(docs_folder, ...)` takes the
values without their `tutorial_` prefix and has `page(folder)` and `generate(out)`.

# Build and release

`python scripts/dev.py build` runs PyInstaller on the spec; the data files listed in `keep` that sit next to
an earlier build are moved aside and put back afterwards (also when the build fails). `release` zips the
build without those files. Needs `pyinstaller` in the environment.

```toml
[tool.devkit.build]
spec = "packaging/mypkg.spec"                # PyInstaller spec (required)
dist = "dist/mypkg"                          # folder the spec builds (required)
keep = ["mypkg.toml", "cache"]               # data files next to the executables: kept through builds, left out of the zip
zip = "mypkg-{version}-{os}.zip"             # zip name; {version}, {os} (windows / macos / linux)
version = "mypkg:__version__"                # "module:attribute" for {version} when [project] has no static version
before = ["mypkg_tools.i18n:compile_all"]    # run before PyInstaller (--no-steps skips them)
```

# Licenses

`python scripts/dev.py licenses` downloads the licence text of every catalogue entry into `<id>.txt` files
(`--all` downloads again, otherwise only the missing ones). Ship the folder as package data. The catalogue is
a TOML file of arrays of tables, each entry with an `id` and a `text` (a plain-text URL). Exit 1 when a
download fails.

```toml
[tool.devkit.licenses]
catalogue = "mypkg/about/licenses.toml"      # TOML with [[any-kind]] tables holding id and text (required)
out = "mypkg/about/licenses"                 # folder of the <id>.txt files (required)
user_agent = "mypkg-dev (https://example.org)"   # HTTP User-Agent of the downloads
```

# Diagrams

`python scripts/dev.py diagrams` turns each `<images>/<name>.tex` into `<name>.svg` next to it: `latex`, then
`dvisvgm` with the text as outlines, so it looks the same in every browser. The SVGs are committed, so building
the docs needs no LaTeX. Each `.tex` must be a whole standalone document (`\documentclass{standalone}` ...
`\begin{document}` tikzpicture `\end{document}`). Needs `latex` and `dvisvgm` (TeX Live, MiKTeX).

```toml
[tool.devkit.diagrams]
images = "docs/_static/images"               # folder of the .tex files, SVGs written beside them
```

# Stub

Stubs come from [stubpy](https://pypi.org/project/stubpy/) 1.7 or later (`pip install stubpy`, in the dev
extra); devkit runs `python -m stubpy ...` from the repository root. stubpy reads its own `[tool.stubpy]`
table, including `[tool.stubpy.docstrings]` (`packages`, `import_root`, `overrides`) for hand-written stubs of
compiled modules. Without stubpy installed the commands print how to install it and exit 2.

Commands (arguments given after a command replace the configured ones and go to stubpy as they are):

- `stub generate`: `stubpy generate <targets> [-o output] <args>`. `stub generate -m mypkg._native
  --include-docstrings` writes a first stub of a compiled module, to type by hand.
- `stub check`: `stubpy check --diff ...`; exit 1 when a stub is stale.
- `stub docstrings sync|check|verify|list`: for hand-written stubs of compiled modules (Cython etc.). `sync`
  copies the module's docstrings into its stub (only docstrings change), `check` exits 1 when one is out of
  date, `verify` exits 1 when the stub's public names or parameter lists differ from the module's, `list`
  prints each module and its stub. With no arguments, `docstring_args`, then stubpy's own configuration.

```toml
[tool.devkit.stub]
targets = ["mypkg"]                          # TARGET arguments of generate / check (absent: stubpy's configured targets)
output = ""                                  # -o: stub root folder ("" : stubpy's output_dir, else next to the sources)
args = []                                    # extra stubpy CLI flags for generate / check, e.g. ["--exclude", "tests/*"]
docstring_args = []                          # default arguments of `stub docstrings ...`, e.g. ["mypkg/_native.pyi"]

[tool.stubpy.docstrings]                     # stubpy's own table: which compiled modules have hand-written stubs
packages = ["mypkg"]                         # folders searched for *.pyx / extensions with a same-stem .pyi
import_root = "."                            # module names are relative to it ("src" for a src layout)
overrides = {"mypkg.core" = "stubs/core.pyi", "mypkg._old" = ""}   # module -> stub; "" drops a module
```

# Tiers

`python scripts/dev.py test [tier] [-- pytest args]` runs a named pytest configuration with the output shown and
written to `<log_dir>/<tier>-<YYYYmmdd-HHMMSS>.log`. A run is
`systemd-run --user --scope -q -p MemoryMax=<cap> nice -n <nice> <runner> <args> <extra>` with `PYTHONPATH`
unset (stray paths break pytest; `--keep-pythonpath` keeps yours) and `OMP_NUM_THREADS` set. Without a working
`systemd-run --user` (Windows, macOS, containers) the cap is skipped, without `nice` the priority. The exit code
is 0 when the run passes, 1 when tests fail, 2 when pytest rejects its arguments or the runner is not found (of a
multi-part tier: the first failing part's). `-q` shows a run's output only when it fails, `-v` prints the command. `--dry-run` prints the commands, `--no-cap`
skips the cap.

```toml
[tool.devkit.tiers]
default = "quick"                            # tier run without a name (default: the first)
log_dir = "build/test-logs"                  # one log file per run
memory_max = "8G"                            # systemd MemoryMax for every tier ("" or absent: no cap)
nice = 10                                    # nice -n (0: none)
omp_threads = 4                              # OMP_NUM_THREADS (0: leave unset)
runner = ["{python}", "-m", "pytest"]        # command before the args (a list, or one string split like a shell
                                             # line); {python} is this interpreter, {venv:.venvs/py3.10} that
                                             # venv's Python (Scripts/ or bin/). `check` runs its tests with it too

[tool.devkit.tiers.quick]                    # a tier: pytest args, or parts
help = "Every fast test."                    # shown in `dev.py test --help`
args = ["tests", "-n", "2", "-m", "not slow"]
memory_max = "14G"                           # any default above can be overridden per tier
env = {MY_FLAG = "1"}                        # added to the environment

[tool.devkit.tiers.full]
help = "Everything, in two runs."
parts = ["quick", "slow"]                    # other tiers (with args) run one after another
```

Every interpreter (the suite on each local venv, one tier per venv and a tier running them all):

```toml
[tool.devkit.tiers.py310]
args = ["tests", "-q", "-p", "no:cacheprovider"]
runner = ["{venv:.venvs/py3.10}", "-m", "pytest"]

[tool.devkit.tiers.pypy]
args = ["tests", "-q", "-p", "no:cacheprovider"]
runner = ["{venv:.venvs/pypy3.11}", "-m", "pytest"]

[tool.devkit.tiers.interpreters]
help = "The suite on every local interpreter."
parts = ["quick", "py310", "pypy"]
```

# Bench

`python scripts/dev.py bench A B [--rounds N] [--warmup N] [--out file.json] [--keep] [-v] -- <command>` runs
one benchmark command against two checkouts alternately (A, B, A, B, ...), so drift on the machine hits both
alike, then prints best-of per key and the B/A ratios. A and B are folders (already built) or git refs, checked
out into a temporary worktree, built with `build`, and removed afterwards. Each run starts in the repository
root with `PYTHONPATH` set to the checkout and `DEVKIT_CHECKOUT` too; in the command `{python}` is this
interpreter and `{checkout}` the side's folder.

The benchmark prints one line per measurement, `<key>: <number> <unit>` (unit ns, us, µs, ms or s; shown in ms,
lower is better), for example `plan N=256: 41.3 ms`; other lines are ignored.

```toml
[tool.devkit.bench]
rounds = 5                                   # A/B pairs (--rounds)
build = ["{python}", "setup.py", "build_ext", "--inplace"]   # run in a ref's temporary worktree
keep_pythonpath = false                      # true: append your PYTHONPATH after the checkout
omp_threads = 4                              # OMP_NUM_THREADS of the runs (0: inherit)
pattern = '^\s*(?P<key>[^:]+?)\s*:\s*(?P<value>[-+0-9.eE]+)\s*(?P<unit>ms)\s*$'   # custom measurement line (groups key, value, optional unit)
```

# Version

`python scripts/dev.py version show` prints the version. `version bump major|minor|patch` and
`version set X.Y.Z` rewrite `__version__ = "..."` in `file` and, in each `also` file, the literal `pattern`
with `{version}` replaced by the old and new version. Only plain `X.Y.Z` is accepted: dirty, pre-release,
`v`-prefixed or partial versions are refused, as is a file that does not contain the expected text. Nothing is
written unless every file checks out. `--dry-run` shows the changes. No git tag is created; the tag command
is printed.

```toml
[tool.devkit.version]
file = "mypkg/__init__.py"                   # module holding __version__ = "X.Y.Z" (required)
tag = "v{version}"                            # tag name printed after a bump ("{version}" for no prefix)
also = [                                     # other places repeating the version
  {file = "README.md", pattern = "rev: {version}"},   # literal text, {version} is the number
]
```

# Notebooks

`python scripts/dev.py notebooks build` turns every lesson script into a Jupyter notebook next to it (or in
`out`) and runs it, so the notebook shows the results on GitHub without anyone running it. Scripts stay plain
Python and remain the only source:

- the module docstring becomes the first markdown cell;
- `# %%` starts a code cell (text after the marker becomes a comment on the cell's first line);
- `# %% [markdown]` starts a markdown cell written as `#` comments;
- a script without markers becomes one code cell; files starting with `_` are skipped.

A cell that should show a picture ends with an expression (`doc`), which a plain `python script.py` run
ignores. Notebooks run in a temporary folder, so files the lessons save do not land in the repository. When a lesson is run by hand, git-ignore what it writes with patterns such as `tutorial/*/*/*.<ext>`.
`build name ...` rebuilds only those scripts; `--no-run` writes the cells without outputs. Consecutive prints to the same
stream in one cell are joined into one output (the kernel splits them by timing), so rebuilding gives the same
notebook and README.
`notebooks check` exits 1 when a notebook is missing or its cells differ from its script. It compares
cell sources only, not outputs, so it is fast and gives the same answer on every OS; use it in CI.
Needs `nbformat`, `nbclient` and `ipykernel` (`dev.py deps` lists them).

```toml
[tool.devkit.notebooks]
source = "tutorial"        # folder of the scripts
out = "tutorial"           # where the .ipynb files go (default: the source folder)
pattern = "*.py"           # which scripts ("*/*.py" for one folder per example)
exclude = ["helpers.py"]   # file names to skip
execute = true             # run notebooks on build (false: cells only)
timeout = 600              # seconds per cell
kernel = "python3"         # Jupyter kernel name
drop = ["image/png"]       # output mimetypes to leave out when another picture type remains (smaller files)
outputs = "tools:outputs"  # optional "module:function" in scripts/ that rewrites each output's mimetypes first
link_notebooks = true      # markdown links to a sibling .py that has a notebook point at the .ipynb (default true)
next_links = false         # end each lesson with "Next: [title](link)" to the following lesson (default false)
readme = false             # also write a GitHub README per lesson (see below; default false)
readme_index = false       # also write an index README per directory of lesson folders (default false)
readme_title = ""          # heading of the index README of the source folder (default: the folder name)
readme_assets = "outputs"  # folder (beside the README) for the picture outputs
readme_width = 480         # widest shown picture in pixels, never above its real width (0: no limit)
readme_max_lines = 40      # text outputs longer than this are cut with a "... (n more lines)" line
```

With `link_notebooks`, a relative Markdown link in a markdown cell (or the docstring) that points at another
built script, such as `[Widgets](../23_widgets/widgets.py)`, becomes a link to that script's notebook
(`../23_widgets/widgets.ipynb`) in the notebook only; the `.py` stays unchanged. Links to other files,
absolute URLs, `#anchors` and scripts that are excluded or not matched by `pattern` are left alone. A link to
a folder holding exactly one matched script resolves like a link to that script. A relative link whose target
does not exist on disk is a warning in `build` and a failure in `check` (URLs and `#anchors` are not checked).

With `next_links`, the last cell of each notebook (and README) is `Next: [<next lesson title>](<link>)`, the
next lesson being the following script in sorted order, so the links cannot go stale. Picture alt texts in the
README are the figure's title (matplotlib: the first Axes title, else the suptitle) or, without one,
`Figure N of <lesson title>`.

With one folder per example (`pattern = "*/*.py"` and `out` left as the source folder), each notebook is
written beside its script and runs in a copy of that folder, so the example can read the files next to it.

## README per lesson

With `readme = true`, `build` also writes `README.md` beside each notebook, so GitHub shows the lesson as a page:
markdown cells as written, code cells as `python` blocks, text outputs as `text` blocks, and every picture
output (SVG, PNG, GIF or JPEG, after the `outputs` hook and `drop`) saved as `outputs/<cell>-<n>.<ext>` and shown
centred through a relative `<p align="center"><img ...></p>`. Links to sibling lessons point at the next
lesson's folder (`../02_transforms/`), which GitHub renders as its README. With lessons directly in the source
folder (no folder per lesson) each page is `<name>.md` with pictures in `<name>-outputs/`.

Output is deterministic (stable names, no timestamps), so rebuilding gives no diff; pictures of an earlier
build in the folder are replaced. With `readme_index = true`, each directory of lesson folders also gets a
`README.md` listing the lessons in order by their first heading. It starts with
`<!-- generated by devkit notebooks -->`, and a README without that first line is never overwritten.

```
tutorial/
  README.md                  index (generated)
  01_first_drawing/
    first_drawing.py
    first_drawing.ipynb
    README.md
    outputs/03-1.svg
```

# Logo

`python scripts/dev.py logo build` renders every logo asset from one vecscript function and writes it to
`output`; nothing is committed or published. `--check` writes nothing and exits 1 when a file on disk differs
from what would be generated (vecscript output is deterministic, so this is the "are the assets stale" check
for CI). The project root is put on `sys.path` to import `source`; without vecscript installed the command
prints "pip install vecscript (add it to your dev extra)" and exits 2.

`source` is `"package.module:function"`, a function `logo(**variant)` returning a `vecscript.Document`. The
variant `default` (no keyword arguments) always exists; every other variant adds `logo-<name>` files.

Per variant: `logo.svg`, `logo-<size>.png` for each size, `logo.ico` (the sizes up to 256) and `logo.icns`.
The default variant also gets `favicon.ico` (16, 32, 48), `apple-touch-icon.png` (180) and `site.webmanifest`,
whose icons list points at `logo-192.png` and `logo-512.png` (added to the PNGs when the sizes lack them).

```toml
[tool.devkit.logo]
source = "mypkg.logo:logo"                   # "module:function" returning a vecscript Document (required)
variants = { dark = { theme = "dark" } }     # name -> keyword arguments of the function
output = "docs/_static/logo"                 # output folder
png_sizes = [16, 32, 48, 64, 128, 256, 512]  # square PNG sizes
formats = ["svg", "png", "ico", "icns", "favicon", "webmanifest"]   # which assets to write (default: all)
presets = ["web"]                           # any of web, ios, android, desktop; --preset overrides
```

Presets: `web` is the set above. `ios` writes `ios/AppIcon.appiconset/` (every iPhone and iPad size plus
the 1024 px marketing icon, on white as the App Store requires, with Xcode's `Contents.json`). `android`
writes `android/mipmap-<density>/ic_launcher.png` for mdpi to xxxhdpi and a 512 px `play-store-icon.png`.
`desktop` writes `desktop/` with an ICO, an ICNS and Linux `hicolor/<n>x<n>/apps/logo.png` sizes plus the
scalable SVG. Platform presets use the default variant.

# Deps

`python scripts/dev.py deps` is always available. It lists the requirements of the enabled tools (the
`[tool.devkit.*]` tables present) next to the core's, the external programs they call, and a ready-to-paste
dev extra (deduplicated, sorted, always with `typer` and the `tomli` marker). `--install` runs
`python -m pip install ...` with the current interpreter. `--check` exits 1 and lists the requirements whose
package is not installed (`importlib.metadata`; a `python_version` marker that does not apply is skipped).
External programs missing from `PATH` are reported on stderr. An enabled tool whose packages are missing is
reported instead of listed; its command says what to install and exits 2, and the other tools keep working.

| Tool | Requirements | External |
| --- | --- | --- |
| core | `typer>=0.12`, `tomli` (Python 3.10) | |
| `check` | `ruff>=0.6`, `pytest>=7.0`, `sphinx` when `docs` is set | |
| `docs` | `sphinx` | |
| `docs_i18n` | `sphinx`, `babel`, `docutils` | |
| `build` | `pyinstaller` | |
| `licenses` | | |
| `diagrams` | | `latex`, `dvisvgm` |
| `stub` | `stubpy>=1.7` | |
| `tiers` | `pytest>=7.0` | |
| `bench` | | `git` |
| `version` | | |
| `logo` | `vecscript` | |
| `notebooks` | `nbformat`, `nbclient`, `ipykernel` | |

Each tool module declares `REQUIRES` and `EXTERNAL` (tuples of strings); `check` also has `requires(cfg)` for
the ones that depend on its table. Docs extras and `pytest-xdist` are the project's to add.

```toml
dev = ["pyinstaller", "pytest>=7.0", "ruff>=0.6", "sphinx", "stubpy>=1.7", "tomli; python_version < '3.11'", "typer>=0.12"]
```

# Doctor

`python scripts/dev.py doctor` reports and checks, in order: the Python version (3.10 or later), the devkit
version (`devkit.__version__`, also `dev.py --version`), whether `pyproject.toml` exists and is valid TOML,
the enabled tools, unknown keys and tables under `[tool.devkit]` and its tool tables (and tiers), and what
`deps --check` finds: packages that are not installed and external programs that are not on `PATH`. It exits 1
when anything is missing or invalid. It also runs when the configuration is broken, so it is the first thing
to try after a failure.

```
python       3.11.0 (/path/to/python)
devkit       1.1.0
pyproject    pyproject.toml
tools        check, docs, tiers
packages     missing: ruff>=0.6
programs     all on PATH

problem: [tool.devkit.check] unknown key 'lnt'
problem: missing packages: ruff>=0.6 (python scripts/dev.py deps --install)
2 problem(s)
```

Without a `pyproject.toml`, or with one that is not valid TOML, every command prints one line,
`devkit: <what is wrong>`, and exits 2.

# Internals

- `paths.py`: a copy in `scripts/devkit` works in the nearest project above it (found from the file's
  location, not the working directory). An installed devkit, or one on `PYTHONPATH`, works in the project of
  the running script (`scripts/dev.py`), else that of the working directory. `SCRIPTS` is the folder of `dev.py`.
- `config.py`: reads `pyproject.toml` (`tomli` on Python 3.10); `[tool.devkit]` holds one table per tool, and
  a tool is offered only when its table exists. A wrong value raises `ConfigError`, shown as
  `devkit: <message>` with exit 2.
- `doctor.py`: `KEYS` lists the keys of each tool table; add a new setting there too, or it is reported as
  unknown. `__version__` lives in `_version.py`.
- `hooks.py`: a hook is a `"module:function"` string importable from `scripts/`, resolved when the tool runs.
- `__init__.py`: `make_app()` registers the general tools, then the project's own; consoles that cannot encode
  a character print `?` instead of failing.
- `_output.py`: the exit codes and the `-q`/`-v` flags every command shares. Give a command the flags with
  `@flags` under its registration, print with `say` (hidden by `-q`) and `detail` (only with `-v`), and exit
  with `OK`, `FAILED` or `USAGE`; `status(code)` turns a program's exit code into one of them.

```toml
[tool.devkit]
tools = ["mypkg_tools:app"]                  # the project's own tools, see Extensions
```

# Extensions

A project adds its own commands and steps without touching `scripts/devkit`.

## Own commands

Put them in `scripts/mypkg_tools/` (a package) or `scripts/mypkg_tools.py` and list them:

```toml
[tool.devkit]
tools = ["mypkg_tools:app", "mypkg_tools.extra:report"]   # "module:attribute", importable from scripts/
```

- A `typer.Typer` becomes a command group, named by its `name=` or else by the module's top-level package
  (`mypkg_tools` becomes `mypkg-tools`).
- A plain function becomes one command, named by the function (`_` as `-`).

Conventions:

- `add_completion=False` and `no_args_is_help=True` on every Typer.
- The Typer's `help` is the module docstring (`help=__doc__`), written as the devkit modules are.
- Command names in kebab-case (`@app.command("sync-translations")`).
- Exit non-zero (`raise typer.Exit(1)`) when something fails.

```python
"""
Project tools: refresh the generated tables and check the translations.
"""

import typer

app = typer.Typer(name="mypkg", help=__doc__, add_completion=False, no_args_is_help=True)


@app.command("refresh-tables")
def refresh_tables() -> None:
    """Rewrite the generated tables."""
    typer.echo("done")
```

## Hooks

A hook is a `"module:function"` string, importable from `scripts/`, called with no arguments.

- `before = [...]` in `[tool.devkit.docs]` and `[tool.devkit.build]`: run first, in order (`--no-steps`
  skips them). A docs step that fails is reported and the build goes on; a build step that fails stops it.
- `hooks = [...]` in `[tool.devkit.check]`: each returns a list of problem lines (empty means fine); any
  problem fails `check`.

```toml
[tool.devkit.docs]
before = ["mypkg_tools.tables:refresh"]

[tool.devkit.check]
hooks = ["mypkg_tools.i18n:check"]
```

# Migration

For projects coming from an older copy of the devkit.

- `[tool.devkit.pyi]` is now `[tool.devkit.stub]` and runs stubpy (1.7 or later). Move `packages`,
  `import_root` and `overrides` to `[tool.stubpy.docstrings]`; `pyi sync` / `check` / `list` become
  `stub docstrings sync` / `check` / `list`, and `stub docstrings verify` compares names and parameters
  (run it after `sync`). The old table name is reported as an error.
- `[tool.devkit.check] omp_threads` defaults to 0 (leave `OMP_NUM_THREADS` as it is); set it to keep a value.
- A build's data files are set aside in `build/kept-data-files` while PyInstaller runs.
- 1.1: every command takes `-q` and `-v`, so `dev.py test tier -v` is the devkit's flag now; pass pytest's own
  after `--` (`dev.py test tier -- -v`). Exit codes are 0, 1 and 2 everywhere (see the README): a program a
  command runs (PyInstaller, Sphinx, pip, pytest) that fails now gives 1, not its own code, and a missing
  input (no `dist` for `release`, no licence catalogue, a runner or `diagrams` tool that is not found) gives 2.
- 1.1.1: `logo build` asks vecscript for PNGs with `pixels=` (its current option); a vecscript that only
  knows `size=` fails. `tests/test_logo.py` renders every asset against the installed vecscript.
- 1.1.2: icon PNGs ask for `pixels=(n, n)`, so they stay square whatever the logo page shape (vecscript 2.49
  reads a single int as the longer side).
- 1.1.3: `devkit.sphinx_nav`, a Sphinx extension for Furo docs: the sidebar keeps its scroll position from page to
  page and prefetches the page under the pointer. `import devkit` no longer imports typer (the app loads on first
  use of `make_app`), so Sphinx can load the extension in a docs environment without the dev tools.
- 1.1.4: `devkit.tutorial_pages`, a Sphinx extension that replaces a project's own `docs/_ext/tutorial_pages.py`.
- 1.1.5: the 3.10-only `import tomli` in `tutorial_pages` and `config` carries `# pyright: ignore[reportMissingImports]`, so pyright on 3.10 without tomli passes; `tutorial_pages` raises the same install hint as `config`.
  Remove that file, list `devkit.tutorial_pages` in `extensions`, and have tests that imported it use `course()`.
