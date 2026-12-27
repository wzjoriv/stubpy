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
     - ``"all"``, ``"none"`` or ``"stdlib"``
     - ``"all"``
     - ``--imports``, ``--no-import``
     - Which modules may be imported. A blocked or failed import falls back to the source. A list was moved to ``allow_imports`` in 1.28.0.

   * - .. _config-allow_imports:

       ``allow_imports``
     - list of ``str``
     - ``[]``
     - ``--allow-import``
     - Modules (``pkg`` or ``pkg.*``) allowed on top of the standard library: when set, ``imports = "all"`` becomes the standard library plus these. ``imports = "none"`` still imports nothing.

   * - .. _config-deny_imports:

       ``deny_imports``
     - list of ``str``
     - ``[]``
     - ``--deny-import``
     - Modules never imported; wins over ``imports`` and ``allow_imports``.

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
     - Stub names that start with ``_``. Dunders and display methods such as ``_repr_html_`` are kept
       either way.

   * - .. _config-keep_used_private:

       ``keep_used_private``
     - ``bool``
     - ``true``
     - ``--keep-used-private``, ``--no-keep-used-private``
     - Keep a private class member that another module of the package reads (``self._x`` in a subclass,
       ``REGISTRY._x`` on an instance), on the class that defines it. No effect with ``include_private``.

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

   * - .. _config-stub_package:

       ``stub_package``
     - ``bool``
     - ``false``
     - ``--stub-package``, ``--no-stub-package``
     - Write each top-level package as a stub-only distribution ``<output>/<pkg>-stubs/``; needs an output folder. See :doc:`../guides/stub-packages`.

   * - .. _config-forward_kwargs:

       ``forward_kwargs``
     - ``bool``
     - ``true``
     - ``--forward-kwargs``, ``--no-forward-kwargs``
     - Expand ``**kwargs`` into the parameters it is forwarded to. See :doc:`../guides/forwarding`. Called ``resolve_kwargs`` before 1.28.0.

   * - .. _config-forward_args:

       ``forward_args``
     - ``bool``
     - ``true``
     - ``--forward-args``, ``--no-forward-args``
     - Expand ``*args`` into the positional parameters it is forwarded to. Called ``resolve_args`` before 1.28.0.

   * - .. _config-types_from_base:

       ``types_from_base``
     - ``bool``
     - ``true``
     - ``--types-from-base``, ``--no-types-from-base``
     - Give an untyped parameter or return of a method override the type of the method it overrides. A best guess; ``false`` turns it off. See :ref:`hints-inherited-types`. Called ``inherit_types`` before 1.28.0.

   * - .. _config-forward_docs:

       ``forward_docs``
     - ``bool``
     - ``true``
     - ``--forward-docs``, ``--no-forward-docs``
     - Add the descriptions of expanded parameters to the function's docstring, in its style. See :ref:`forwarded-docs`. Called ``forwarded_docs`` before 1.28.0.

   * - .. _config-forward_docs_limit:

       ``forward_docs_limit``
     - ``int``
     - ``15``
     - ``--forward-docs-limit``
     - Most entries ``forward_docs`` adds to one docstring; above it, a See Also reference to the source is added instead. Called ``forwarded_docs_limit`` before 1.28.0.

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

   * - .. _config-version_branches:

       ``version_branches``
     - ``"emit"`` or ``"resolve"``
     - ``"emit"``
     - ``--version-branches``
     - ``emit`` copies ``sys.version_info`` / ``sys.platform`` blocks with every branch; ``resolve`` keeps only the branch the running interpreter takes.

   * - .. _config-overridden_final:

       ``overridden_final``
     - ``"drop"`` or ``"keep"``
     - ``"drop"``
     - ``--overridden-final``
     - ``drop`` declares a ``Final`` class attribute that a subclass overrides, or that overrides a writable base attribute, with its plain type and warns; ``keep`` keeps the ``Final``. See :ref:`overridden-final`.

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

   * - .. _config-default_inference:

       ``default_inference``
     - ``"source"`` | ``"all"``
     - ``"source"``
     - ``--default-inference``
     - Where an unannotated parameter takes the type of its literal default (``n=3`` gives ``n: int = 3``):
       ``"source"`` in Python functions only; ``"all"`` also in compiled callables, whose text signatures
       often carry placeholder defaults (``float64(value=0, /)`` accepts any number). See :doc:`../guides/compiled`.

   * - .. _config-array_metadata:

       ``array_metadata``
     - ``bool``
     - ``false``
     - ``--array-metadata``, ``--no-array-metadata``
     - Keep nanobind array shape, order and device as ``Annotated[NDArray[...], dict(...)]``. See :doc:`../guides/compiled`.

Merge
-----

See :doc:`../guides/merge`.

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
