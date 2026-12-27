# stubpy

Generate accurate `.pyi` stubs for your Python package, with `**kwargs` and `*args` traced back to the parameters they forward to. Standard library only.

[![Tests](https://github.com/wzjoriv/stubpy/actions/workflows/ci.yml/badge.svg)](https://github.com/wzjoriv/stubpy/actions/workflows/ci.yml)
[![Docs](https://github.com/wzjoriv/stubpy/actions/workflows/docs.yml/badge.svg)](https://github.com/wzjoriv/stubpy/actions/workflows/docs.yml)
[![PyPI](https://img.shields.io/pypi/v/stubpy)](https://pypi.org/project/stubpy/)
[![Python](https://img.shields.io/pypi/pyversions/stubpy)](https://pypi.org/project/stubpy/)
[![Free-threaded](https://img.shields.io/badge/free--threaded-3.14t-blue)](https://github.com/wzjoriv/stubpy/actions/workflows/ci.yml)
[![Pyodide](https://img.shields.io/badge/pyodide-supported-blue)](https://github.com/wzjoriv/stubpy/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/wzjoriv/stubpy/blob/main/LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

## Example

```python
# shapes.py
class Shape:
    def __init__(self, color: str = "black", opacity: float = 1.0): ...


class Rect(Shape):
    def __init__(self, width: float, height: float, **kwargs):
        super().__init__(**kwargs)
```

`stubpy render shapes.py`:

```python
class Shape:
    def __init__(self, color: str = "black", opacity: float = 1.0) -> None: ...

class Rect(Shape):
    def __init__(
        self,
        width: float,
        height: float,
        *,
        color: str = "black",
        opacity: float = 1.0,
    ) -> None: ...
```

`Rect` passes `**kwargs` on to `Shape`, so its stub lists the parameters it really accepts.

## Install

```bash
pip install stubpy             # into the current environment
uv add --dev stubpy            # as a project dev dependency
```

stubpy also works as a standalone tool for any project, without adding it to that project:

```bash
pipx install stubpy            # or: uv tool install stubpy
uvx stubpy src/mypkg -o stubs  # one-off run, nothing installed
```

To import a package while stubbing it, run stubpy in that package's environment (or install it with
`pipx inject stubpy mypkg`); stubpy can also stub from the source alone with `--no-import`.

## Use

```bash
stubpy src/mypkg -o stubs        # write stubs/mypkg/**/*.pyi
stubpy check --diff              # exit 1 when a stub is stale (targets from [tool.stubpy])
stubpy render mypkg/core.py      # print one stub
```

```python
import stubpy

report = stubpy.generate("src/mypkg", "stubs")   # write stubs
print(stubpy.render("mypkg/core.py").text)       # one module, nothing written
stubpy.check("src/mypkg", "stubs").ok            # False when a stub is stale
```

## Features

| Feature | What you get |
|---|---|
| [`**kwargs` / `*args` back-tracing](https://wzjoriv.github.io/stubpy/stable/guides/forwarding.html) | Forwarded parameters written into the signature, through `super()`, `cls(...)`, methods and wrappers. |
| [Source and runtime](https://wzjoriv.github.io/stubpy/stable/explanation/source-and-runtime.html) | The source is parsed and the module imported, the better answer kept per symbol; [`--imports none`](https://wzjoriv.github.io/stubpy/stable/guides/imports.html) runs nothing. |
| [Output as written](https://wzjoriv.github.io/stubpy/stable/guides/output.html) | Aliases, defaults and `sys.version_info` / `sys.platform` branches kept, with their imports. |
| [Whole packages](https://wzjoriv.github.io/stubpy/stable/guides/first-stubs.html) | `stubpy src/mypkg -o stubs` stubs a tree, `__init__.pyi` included; `--prune` removes stubs of deleted modules. |
| [Hand edits kept](https://wzjoriv.github.io/stubpy/stable/guides/merge.html) | `# stubpy: manual begin` / `end` blocks survive regeneration. |
| [Stale-stub checks](https://wzjoriv.github.io/stubpy/stable/guides/ci.html) | `stubpy check` exits `1` on missing or stale stubs; `--typecheck` runs mypy or pyright over them; pre-commit hooks. |
| [Hints](https://wzjoriv.github.io/stubpy/stable/guides/hints.html) | `@hint.signature`, `@hint.returns`, `@hint.ignore` for what introspection misses; `--infer-types` reads docstrings. |
| [Compiled modules](https://wzjoriv.github.io/stubpy/stable/guides/compiled.html) | C API, Cython, pybind11 and nanobind, from the built module or its sources; `stubpy docstrings sync` for hand-written stubs. |
| [Stub-only packages](https://wzjoriv.github.io/stubpy/stable/guides/stub-packages.html) | `--stub-package` writes a PEP 561 `<pkg>-stubs` distribution, ready to build. |
| [Configuration](https://wzjoriv.github.io/stubpy/stable/guides/configure.html) | `[tool.stubpy]` in `pyproject.toml`; flags override it. |
| [Extension points](https://wzjoriv.github.io/stubpy/stable/guides/extending.html) | Annotation handlers, forwarding resolvers and stub hooks. |

CPython 3.10 to 3.15 (free-threaded 3.14t included), PyPy, GraalPy and Pyodide. No dependencies.

## Configuration

```toml
# pyproject.toml
[tool.stubpy]
targets    = ["src/mypkg"]
output_dir = "stubs"
```

With this, `stubpy` and `stubpy check` need no arguments.

## CI and pre-commit

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/wzjoriv/stubpy
    rev: 1.55.0
    hooks:
      - id: stubpy-check
```

```yaml
# GitHub Actions step
- run: stubpy check --diff --typecheck
```

## Tutorial

A [course of short lessons](https://wzjoriv.github.io/stubpy/stable/tutorial/index.html), each a script and a notebook, from a first stub to a
stub-only package ([on GitHub](https://github.com/wzjoriv/stubpy/tree/main/tutorial)):

1. Basics: a module, a package, and where each type comes from
2. Forwarding: `**kwargs` and `*args` passed on to other callables
3. Source and runtime: what stubpy imports, and stubs from source alone
4. In a project: configuration, hand edits and stale stubs in CI
5. Advanced: Cython sources, native docstrings, custom annotations and stub packages

## Documentation

- **Start:** [installation](https://wzjoriv.github.io/stubpy/stable/start/installation.html), [quickstart](https://wzjoriv.github.io/stubpy/stable/start/quickstart.html), [tutorial](https://wzjoriv.github.io/stubpy/stable/tutorial/index.html)
- **Guides:** [your package](https://wzjoriv.github.io/stubpy/stable/guides/first-stubs.html), [forwarding](https://wzjoriv.github.io/stubpy/stable/guides/forwarding.html), [imports](https://wzjoriv.github.io/stubpy/stable/guides/imports.html), [hints](https://wzjoriv.github.io/stubpy/stable/guides/hints.html), [hand edits](https://wzjoriv.github.io/stubpy/stable/guides/merge.html), [CI](https://wzjoriv.github.io/stubpy/stable/guides/ci.html), [compiled modules](https://wzjoriv.github.io/stubpy/stable/guides/compiled.html), [stub packages](https://wzjoriv.github.io/stubpy/stable/guides/stub-packages.html), [all guides](https://wzjoriv.github.io/stubpy/stable/sections/guides.html)
- **Reference:** [command line](https://wzjoriv.github.io/stubpy/stable/reference/cli.html), [configuration keys](https://wzjoriv.github.io/stubpy/stable/reference/config.html), [API](https://wzjoriv.github.io/stubpy/stable/reference/api/index.html)
- **Explanation:** [source and runtime](https://wzjoriv.github.io/stubpy/stable/explanation/source-and-runtime.html), [architecture](https://wzjoriv.github.io/stubpy/stable/explanation/architecture.html)

## Contributing

Setup and the project's conventions are in the
[contributing guide](https://wzjoriv.github.io/stubpy/stable/contributing.html).

## License

MIT. See [LICENSE](https://github.com/wzjoriv/stubpy/blob/main/LICENSE).
