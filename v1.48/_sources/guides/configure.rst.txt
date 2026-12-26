Configure stubpy
================

After this page your options live in one file, and ``stubpy`` and ``stubpy check`` run with no
arguments.

Tutorial lesson: :doc:`../tutorial/04_in_a_project/01_configure_in_pyproject/index`.

.. code-block:: toml

   # pyproject.toml
   [tool.stubpy]
   targets    = ["src/mypkg"]      # what `stubpy` and `stubpy check` act on with no paths
   modules    = ["mypkg._native"]  # importable modules to stub by name
   output_dir = "stubs"            # stub root
   imports    = ["mypkg"]          # the standard library and mypkg may be imported
   extend_exclude = ["**/_vendor/*"]

.. code-block:: console

   $ stubpy            # generate
   $ stubpy check      # CI

Every key, with its type, default and flag, is in :doc:`../reference/config`.

Where options come from
-----------------------

In order of precedence:

1. command-line flags,
2. the nearest ``stubpy.toml``, or a ``[tool.stubpy]`` table in the nearest ``pyproject.toml``,
3. the defaults.

The search starts at the first existing target (or the working folder) and walks upward. In
one folder ``stubpy.toml`` wins over ``pyproject.toml``. ``--no-config`` skips the search.

In ``stubpy.toml`` the keys are top-level, with no ``[tool.stubpy]`` header:

.. code-block:: toml

   # stubpy.toml
   targets    = ["src/mypkg"]
   output_dir = "stubs"

Keys are the field names of :class:`~stubpy.Config`; dashes are accepted
(``include-private``). Relative ``targets`` and ``output_dir`` resolve against the folder that
holds the file, not the working directory. Booleans must be real booleans (``true``), not
strings, and a single string is accepted where a list is expected (``targets = "src/mypkg"``).
An unknown key is an error with the closest valid name, and a key that was renamed is an
error that names its replacement:

.. code-block:: text

   stubpy.toml: Unknown stubpy option 'incldue_private'; did you mean 'include_private'?
   stubpy.toml: 'inherit_types' was renamed to 'types_from_base' in 1.28.0

On Python 3.10 without ``tomli`` a small built-in parser reads the subset stubpy needs
(sections, strings, booleans, numbers, string arrays, comments).

.. _what-gets-skipped:

What gets skipped
-----------------

A folder target skips these by default:

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Pattern
     - Skips
   * - ``.*``
     - Hidden files and folders.
   * - ``__pycache__``, ``build``, ``dist``, ``.venv``, ``venv``, ``.git``, ``.tox``, ``.nox``
     - Caches, build output, environments and tool folders.
   * - ``*.egg-info``
     - Packaging metadata folders.
   * - ``<non-identifier>``
     - Built-in rule: folders and module files whose name Python cannot import
       (``name copy.py``, ``foo-bar.py``, ``2thing.py``, backup copies).

A pattern that contains ``/`` matches the path relative to the folder target; one without
matches any single folder or file name on the path. ``extend_exclude`` adds to the defaults,
and ``exclude`` replaces them:

.. code-block:: toml

   [tool.stubpy]
   extend_exclude = ["tests", "mypkg/_vendor/*"]   # on top of the defaults

   # or replace the defaults; this one keeps hidden folders in:
   # exclude = ["__pycache__", "build", "dist", ".venv", "venv", "*.egg-info",
   #            ".git", ".tox", ".nox", "<non-identifier>"]

A file named directly as a target is always processed, so a hidden or oddly named file passed
explicitly works as a loose script. Skipped files never count as failures.
``--show-excluded`` lists each skipped path with the pattern that matched:

.. code-block:: console

   $ stubpy generate . --show-excluded
   excluded .hidden/x.py (.*)
   excluded build/y.py (build)
   excluded mypkg/core copy.py (<non-identifier>)
   wrote mypkg/__init__.pyi
   wrote mypkg/core.pyi
   Generated 2 stubs, 0 failed.

:attr:`Report.excluded <stubpy.Report.excluded>` holds the same ``(path, pattern)`` pairs.

Docstring targets
-----------------

``stubpy docstrings`` (see :doc:`compiled`) reads the stubs it acts on from the
``[tool.stubpy.docstrings]`` table when it gets no STUB and no ``-m``. Paths are relative to the
config file.

.. code-block:: toml

   [tool.stubpy.docstrings]
   packages    = ["mypkg"]    # folders searched for *.pyx / compiled modules with a same-stem .pyi beside them
   import_root = "src"        # module names are relative to it; default: found by walking up __init__.py folders
   overrides   = {"mypkg.core" = "stubs/core.pyi", "mypkg._old" = ""}

``overrides`` maps a module to a stub path; an empty string drops a discovered module.

From Python
-----------

:class:`~stubpy.Config` is a frozen dataclass; every field has a default.
:func:`~stubpy.load_config` reads the file the command line would read.

.. code-block:: python

   import stubpy
   from stubpy import Config

   cfg = Config(imports="none", include_private=True)   # strings coerce to the enums
   cfg2 = cfg.replace(union_style="legacy")              # a validated copy
   cfg3 = Config.from_dict({"include-private": True})    # a [tool.stubpy] table

   stubpy.generate("src/mypkg", config=cfg)
   stubpy.generate(config=stubpy.load_config())          # targets from the file

A bad value raises ``ValueError`` (unknown enum value or key) or ``TypeError`` (wrong type),
naming the allowed values. The ``[tool.stubpy.docstrings]`` table is ``Config(docstrings={...})``,
coerced to :class:`~stubpy.config.DocstringTargets`.

See also: :doc:`../reference/config`, :doc:`imports`, :doc:`output`.
