Configuration keys
==================

Every key of ``[tool.stubpy]`` (in ``pyproject.toml``) or ``stubpy.toml``, grouped by what it
controls. Keys are the field names of :class:`~stubpy.Config`; dashes are accepted. A flag
overrides its key; every boolean key has a ``--key`` / ``--no-key`` pair, so the command
line can undo the file. An invalid file is reported with all its unknown keys and bad values
at once. Where the file is found and how values are read is in
:doc:`../guides/configure`.

Imports
-------

See :doc:`../guides/imports`.

.. list-table::
   :header-rows: 1
   :widths: 18 18 12 20 32

   * - Key
     - Type
     - Default
     - Flag
     - Description

   * - .. _config-imports:

       ``imports``
     - ``"all"``, ``"none"``, ``"stdlib"`` or list of ``str``
     - ``"all"``
     - ``--imports``, ``--allow-import``, ``--no-import``
     - Which modules may be imported; a list allows the standard library plus those names. A blocked or failed import falls back to the source.

   * - .. _config-deny_imports:

       ``deny_imports``
     - list of ``str``
     - ``[]``
     - ``--deny-import``
     - Modules never imported; wins over ``imports``.

   * - .. _config-import_timeout:

       ``import_timeout``
     - number
     - ``300``
     - ``--import-timeout``
     - Seconds one module may take to import; a longer import stops the run with exit code 2. ``0`` disables the limit.

   * - .. _config-isolate_imports:

       ``isolate_imports``
     - ``bool``
     - ``false``
     - ``--isolate-imports``, ``--no-isolate-imports``
     - Import each module in a child process first; one that does not finish within ``import_timeout`` is stubbed from source with a WARNING. Every module is imported twice.

       .. deprecated:: 1.21.0
          The key ``isolate`` and the flags ``--isolate`` / ``--no-isolate`` still work, with a
          warning; use ``isolate_imports``. They are removed in 1.23.0.

Selection and exclusion
-----------------------

See :doc:`../guides/configure`.

.. list-table::
   :header-rows: 1
   :widths: 18 18 12 20 32

   * - Key
     - Type
     - Default
     - Flag
     - Description

   * - .. _config-targets:

       ``targets``
     - list of ``str``
     - ``[]``
     - positional ``TARGET``
     - Files, folders or globs to act on when none are given.

   * - .. _config-modules:

       ``modules``
     - list of ``str``
     - ``[]``
     - ``-m``, positional ``TARGET``
     - Dotted module names to act on when none are given.

   * - .. _config-exclude:

       ``exclude``
     - list of ``str``
     - see :ref:`what-gets-skipped`
     - ``--exclude``
     - Patterns of files and folders a folder target skips. Setting it replaces the defaults; ``[]`` turns them all off.

   * - .. _config-extend_exclude:

       ``extend_exclude``
     - list of ``str``
     - ``[]``
     - ``--extend-exclude``
     - Patterns added to ``exclude`` (or to its defaults).

   * - .. _config-include_private:

       ``include_private``
     - ``bool``
     - ``false``
     - ``--include-private``, ``--no-include-private``
     - Stub names that start with ``_``.

   * - .. _config-respect_all:

       ``respect_all``
     - ``bool``
     - ``true``
     - ``--respect-all``, ``--no-respect-all``
     - When a module defines ``__all__``, stub only the names it lists.

Output
------

See :doc:`../guides/output`.

.. list-table::
   :header-rows: 1
   :widths: 18 18 12 20 32

   * - Key
     - Type
     - Default
     - Flag
     - Description

   * - .. _config-output_dir:

       ``output_dir``
     - ``str`` or ``None``
     - ``None``
     - ``-o``, ``--output-dir``
     - Stub root used when no output folder is given. Without it each stub is written next to its source. The keyword of :func:`~stubpy.generate` and :func:`~stubpy.check` is ``output_dir`` too.

       .. deprecated:: 1.21.0
          The flag ``--output`` and the keyword ``output=`` still work, with a warning; use
          ``--output-dir`` and ``output_dir=``. They are removed in 1.23.0.

   * - .. _config-stub_package:

       ``stub_package``
     - ``bool``
     - ``false``
     - ``--stub-package``, ``--no-stub-package``
     - Write each top-level package as a stub-only distribution ``<output>/<pkg>-stubs/``; needs an output folder. See :doc:`../guides/stub-packages`.

   * - .. _config-resolve_kwargs:

       ``resolve_kwargs``
     - ``bool``
     - ``true``
     - ``--resolve-kwargs``, ``--no-resolve-kwargs``
     - Expand ``**kwargs`` into the parameters it is forwarded to. See :doc:`../guides/forwarding`.

   * - .. _config-resolve_args:

       ``resolve_args``
     - ``bool``
     - ``true``
     - ``--resolve-args``, ``--no-resolve-args``
     - Expand ``*args`` into the positional parameters it is forwarded to.

   * - .. _config-union_style:

       ``union_style``
     - ``"modern"`` or ``"legacy"``
     - ``"modern"``
     - ``--union-style``
     - ``modern`` writes ``X | None``; ``legacy`` writes ``Optional[X]`` and ``Union[X, Y]``.

   * - .. _config-alias_style:

       ``alias_style``
     - ``"legacy"``, ``"pep695"`` or ``"auto"``
     - ``"legacy"``
     - ``--alias-style``
     - ``legacy`` writes ``X: TypeAlias = ...``; ``pep695`` writes ``type X = ...``; ``auto`` picks ``pep695`` on Python 3.12+.

       .. deprecated:: 1.21.0
          The value ``"compatible"`` still works, with a warning; use ``"legacy"``. It is removed in 1.23.0.

   * - .. _config-version_branches:

       ``version_branches``
     - ``"emit"`` or ``"resolve"``
     - ``"emit"``
     - ``--version-branches``
     - ``emit`` copies ``sys.version_info`` / ``sys.platform`` blocks with every branch; ``resolve`` keeps only the branch the running interpreter takes.

   * - .. _config-line_length:

       ``line_length``
     - ``int``
     - ``88``
     - ``--line-length``
     - Columns a ``def`` may use on one line; a longer signature gets one parameter per line. Without a stubpy setting, ruff's ``line-length`` is used. ``0`` splits every signature with more than two parameters.

   * - .. _config-target_python:

       ``target_python``
     - ``str``
     - ``"3.10"``
     - ``--target-python``
     - Oldest Python the stubs must import on. ``typing`` names added later (``Self``, ``override``, ``TypeIs``, ...) are imported from ``typing_extensions``.

   * - .. _config-include_docstrings:

       ``include_docstrings``
     - ``bool``
     - ``false``
     - ``--include-docstrings``, ``--no-include-docstrings``
     - Use each symbol's docstring as its stub body instead of ``...``.

   * - .. _config-infer_types:

       ``infer_types``
     - ``bool``
     - ``false``
     - ``--infer-types``, ``--no-infer-types``
     - Fill missing parameter and return types from NumPy, Google or Sphinx docstrings. See :doc:`../guides/hints`.

   * - .. _config-array_metadata:

       ``array_metadata``
     - ``bool``
     - ``false``
     - ``--array-metadata``, ``--no-array-metadata``
     - Keep nanobind array shape, order and device as ``Annotated[NDArray[...], dict(...)]``. See :doc:`../guides/compiled`.

Merge
-----

See :doc:`../guides/incremental`.

.. list-table::
   :header-rows: 1
   :widths: 18 18 12 20 32

   * - Key
     - Type
     - Default
     - Flag
     - Description

   * - .. _config-merge:

       ``merge``
     - ``"auto"``, ``"always"`` or ``"never"``
     - ``"auto"``
     - ``--merge``
     - Merge into an existing ``.pyi``. ``"auto"`` merges only into stubs with ``# stubpy:`` markers; ``"always"`` always merges; ``"never"`` overwrites.

       .. deprecated:: 1.21.0
          The key ``incremental`` (``true`` is ``"always"``, ``false`` is ``"never"``) and the
          flags ``--incremental``, ``--incremental=auto`` and ``--no-incremental`` still work, with a
          warning; use ``merge`` and ``--merge``. The attributes ``Config.isolate`` and ``Config.incremental``
          warn the same way; ``AliasStyle.COMPATIBLE`` is a plain alias of ``AliasStyle.LEGACY``. All are removed in 1.23.0.

   * - .. _config-prune:

       ``prune``
     - ``bool``
     - ``false``
     - ``--prune``, ``--no-prune``
     - After a folder run, remove (``generate``) or report as stale (``check``) the ``.pyi`` files no module produced; stubs tracked by git are kept.

Cache
-----

See :doc:`../guides/ci`.

.. list-table::
   :header-rows: 1
   :widths: 18 18 12 20 32

   * - Key
     - Type
     - Default
     - Flag
     - Description

   * - .. _config-cache:

       ``cache``
     - ``bool``
     - ``false``
     - ``--cache``, ``--no-cache``
     - Reuse the stub of each module whose source and package imports are unchanged since the last run. A different config, stubpy or Python resets it; installed packages are not tracked, so clear the folder after upgrading a dependency the stubs import.

   * - .. _config-cache_dir:

       ``cache_dir``
     - ``str``
     - ``".stubpy_cache"``
     - ``--cache-dir``
     - Folder of the run cache: relative to the config file's folder in a file, to the working folder on the command line.

Docstrings
----------

See :doc:`../guides/compiled`.

.. list-table::
   :header-rows: 1
   :widths: 18 18 12 20 32

   * - Key
     - Type
     - Default
     - Flag
     - Description

   * - .. _config-docstrings:

       ``docstrings``
     - table
     - empty
     - 
     - The ``[tool.stubpy.docstrings]`` table (``packages``, ``import_root``, ``overrides``): the stubs ``stubpy docstrings`` acts on with no STUB and no ``-m``. See :doc:`../guides/configure`.

Checks and reporting
--------------------

See :doc:`../guides/ci`.

.. list-table::
   :header-rows: 1
   :widths: 18 18 12 20 32

   * - Key
     - Type
     - Default
     - Flag
     - Description

   * - .. _config-typecheck:

       ``typecheck``
     - ``bool``
     - ``false``
     - ``--typecheck``, ``--no-typecheck``
     - Type-check the written stubs with mypy (or pyright) and report each error as a WARNING on its stub.

   * - .. _config-strict:

       ``strict``
     - ``bool``
     - ``false``
     - ``--strict``, ``--no-strict``
     - Count WARNING diagnostics as failures (exit code 1).

   * - .. _config-verbose:

       ``verbose``
     - ``bool``
     - ``false``
     - ``-v``, ``--verbose``, ``--no-verbose``
     - Report INFO diagnostics on the command line.
