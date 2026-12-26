# devkit

Project-agnostic developer tools (lint, test, docs, docs translations, build, licences, diagrams, stubs, test
tiers, benchmarks, versioning, logo assets, notebooks, requirements) behind one typer app, configured from the
`[tool.devkit.*]` tables of a project's `pyproject.toml`. A tool is offered only when its table exists, so a
project with no tables gets `deps` alone.

## Adopt it in a project

1. Get the package, in either of two ways:
   - **Copy** this folder verbatim to `scripts/devkit` (leave out `.git`). Never edit the copy; changes go
     to this repository first and are copied again.
   - **Install** it into the project's environment: `pip install /path/to/devkit` (or a git URL). The
     project then keeps no copy.
2. Write `scripts/dev.py`:

   ```python
   from devkit import make_app

   app = make_app()

   if __name__ == "__main__":
       app()
   ```

3. Add a `[tool.devkit.<tool>]` table for each tool you want (keys below; every key has a default unless
   marked required).
4. Run `python scripts/dev.py doctor` to check the setup, `python scripts/dev.py deps` for the dev extra the
   tools need (`--install` installs it), then `python scripts/dev.py --help`.

The project root is the nearest folder holding a `pyproject.toml`: above the copy in `scripts/devkit`, else
above the running `dev.py`, else above the working directory. The project's own tools and hooks are imported
from the folder of `dev.py`.

## Minimal example

The smallest useful setup is `scripts/dev.py` (above) and one table in `pyproject.toml`:

```toml
[tool.devkit.check]
lint = ["mypkg"]
tests = ["-q"]
```

```
python scripts/dev.py doctor       # Python, devkit, pyproject.toml, settings, installed packages
python scripts/dev.py deps         # what the enabled tools need, as a dev extra
python scripts/dev.py check        # ruff, then pytest
```

`doctor` exits 1 when something is missing or invalid. A key or table the devkit does not know (a typo)
is a warning in every command, and a missing or invalid `pyproject.toml` is one line and exit 2 (see
[Exit codes and flags](#exit-codes-and-flags)).

## Tools

The full description and a commented snippet of each table are in [NOTES.md](NOTES.md).

| Table | Commands | Keys | Does |
| --- | --- | --- | --- |
| `check` | `check [--no-docs] [--keep-pythonpath]` | `lint`, `tests`, `docs`, `docs_out`, `hooks`, `omp_threads`, `lint_command`, `tests_command`, `docs_command` | lint, tests, docs build with warnings as errors, own checks; each step's command can be replaced |
| `docs` | `docs [--clean] [--open] [--no-steps]` | `source`, `out`, `before` | build the Sphinx docs after the project's steps |
| `docs_i18n` | `docs-i18n update\|status\|export\|fill\|check\|build` | `languages` (required), `source`, `locales`, `templates`, `out`, `source_language`, `skip`, `glossary`, `reuse`, `about` | translate Sphinx docs: gettext catalogues, JSON for translators, markup checks, a language menu |
| `build` | `build [--no-steps]`, `release` | `spec`, `dist` (required), `keep`, `zip`, `version`, `before` | PyInstaller build keeping the data files beside it, and a zip without them |
| `licenses` | `licenses [--all]` | `catalogue`, `out` (required), `user_agent` | download licence texts |
| `diagrams` | `diagrams` | `images` | TikZ to SVG |
| `stub` | `stub generate\|check`, `stub docstrings sync\|check\|verify\|list` | `targets`, `output`, `args`, `docstring_args` | stubpy: write and check stubs; docstrings, names and parameters of hand-written stubs of compiled modules |
| `tiers` | `test [tier] [-- args]` | `default`, `log_dir`, `memory_max`, `nice`, `omp_threads`, `runner`; per tier `help`, `args` or `parts`, `env` and any default | named, memory-capped, logged test runs |
| `bench` | `bench A B [-- command]` | `rounds`, `build`, `keep_pythonpath`, `omp_threads`, `pattern` | interleaved A/B benchmarks |
| `version` | `version show\|bump\|set` | `file` (required), `tag`, `also` | `__version__` and the files that repeat it |
| `logo` | `logo build [--preset ...] [--check]` | `source` (required), `variants`, `output`, `png_sizes`, `formats`, `presets` | logo assets from one vecscript function: web, iOS, Android, desktop |
| `notebooks` | `notebooks build\|check` | `source`, `out`, `pattern`, `exclude`, `execute`, `timeout`, `kernel`, `drop`, `outputs` | example scripts as executed Jupyter notebooks |
| (always) | `deps [--install] [--check]` | | requirements of the enabled tools as a dev extra |
| (always) | `doctor`, `--version` | | check the setup (exit 1 on a problem); the devkit version |

Two Sphinx extensions go in `extensions` of `docs/conf.py` (with `ROOT / "scripts"` on `sys.path`) and need no
typer:

- `devkit.sphinx_nav` (Furo docs) keeps the sidebar at the same scroll position from page to page and prefetches
  the page under the pointer.
- `devkit.tutorial_pages` (MyST docs) turns the READMEs of `tutorial/` into the site's Tutorial pages, with links to
  the repository named in `pyproject.toml`; its `tutorial_*` config values are in
  [NOTES.md](NOTES.md#sphinx-extensions).

The project's own commands: `[tool.devkit] tools = ["module:attribute", ...]`, importable from `scripts/`
(a `typer.Typer` becomes a command group, a function a command). Steps run by a tool (`before`, `hooks`) are
`"module:function"` strings in its table. See Extensions in [NOTES.md](NOTES.md).

## Exit codes and flags

Every command exits with one of three codes:

| Code | Meaning |
| --- | --- |
| 0 | ok |
| 1 | a check found problems (failing tests, stale files, missing packages, a failed download or build) |
| 2 | a usage or configuration error (bad option, unknown tier, invalid setting, missing `pyproject.toml`, a tool or file that is not there) |

Every command that prints takes `-q`/`--quiet` (only problems; `check` and `test` show a step's output only when
it fails) and `-v`/`--verbose` (also each command run). Both together is a usage error. Unknown keys are a warning
(hidden by `-q`), not an error.

## Migrating from an older copy

See [Migration](NOTES.md#migration) in NOTES.md.

## Development

Lint with `ruff check .` (settings in `pyproject.toml`: line length 130; rules F, E, W, B, PIE, C4).

## Principles

- **Local by default.** Every tool works on the local checkout only: nothing is committed, tagged, pushed,
  uploaded or published unless the command exists for that purpose (`licenses` downloads licence texts;
  `version` only rewrites files and prints the tag command for you to run).
- **Internal names start with `_`** (`_file.py`, `_folder/`); everything else is the tool's public surface.
