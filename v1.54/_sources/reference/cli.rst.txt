Command line
============

.. code-block:: text

   stubpy [generate] [TARGET ...] [-m MODULE] [-o OUT] [--dry-run] [--diff] [OPTIONS]
   stubpy check [TARGET ...] [-m MODULE] [-o OUT] [--diff] [OPTIONS]
   stubpy render (TARGET | -m MODULE) [OPTIONS]
   stubpy docstrings {list,sync,check,verify} [-m MODULE] [--no-config] [-q] [STUB ...]
   stubpy --version

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Command
     - What it does
   * - ``generate``
     - Write stubs. The default: ``stubpy mod.py`` is ``stubpy generate mod.py``.
   * - ``check``
     - Compare the stubs on disk with what ``generate`` would write; write nothing; exit ``1``
       when one is missing or stale. See :doc:`../guides/ci`.
   * - ``render``
     - Print one module's stub to stdout. Takes exactly one target: a file or a dotted module
       name (a glob only when it matches a single file), or ``-m MODULE`` as for ``generate``.
   * - ``docstrings``
     - Keep a hand-written stub of a compiled module in step with it. See
       :doc:`../guides/compiled`.

``python -m stubpy`` is the same command.

.. _cli-targets:

Targets
-------

A ``TARGET`` is a ``.py`` file, an extension module, a folder (searched recursively), a quoted
glob (``"src/**/*.py"``) or a dotted module name (``mypkg.core``). With no target, the
``targets`` and ``modules`` of the config file are used. See :doc:`../guides/first-stubs`.

Options
-------

``generate``, ``check`` and ``render`` take these options, grouped in the help by what they
control. Each flag overrides the config key in its row; a pair such as ``--strict`` /
``--no-strict`` sets a boolean key either way, so the command line can undo the config file.
Flags marked *(no effect on render)* only matter for runs that write or compare files; render's
help does not list them.

.. list-table::
   :header-rows: 1
   :widths: 30 18 52

   * - Option
     - Config key
     - Effect

   * - .. _cli-output:

       ``-o OUT``, ``--output-dir OUT``
     - :ref:`output_dir <config-output_dir>`
     - A ``.pyi`` file for a single file target, otherwise a stub root folder; without it, ``output_dir``, else next to each source. ``generate`` and ``check`` only. See :doc:`../guides/first-stubs`.

   * - .. _cli-module:

       ``-m MODULE``, ``--module MODULE``
     - :ref:`modules <config-modules>`
     - An importable module (compiled or not) to stub by dotted name. Repeatable. ``generate`` and ``check`` only.

   * - .. _cli-dry-run:

       ``--dry-run``
     - 
     - Write nothing; list the stubs that would change (with ``--diff``, their diffs). ``generate`` only.

   * - .. _cli-diff:

       ``--diff``
     - 
     - Print a unified diff for each stub that changes (``generate``, which still writes) or is stale (``check``).

   * - .. _cli-imports:

       ``--imports {all,none,stdlib}``
     - :ref:`imports <config-imports>`
     - Which modules may be imported. See :doc:`../guides/imports`.

   * - .. _cli-no-import:

       ``--no-import``
     - :ref:`imports <config-imports>`
     - Same as ``--imports none``.

   * - .. _cli-allow-import:

       ``--allow-import NAME``
     - :ref:`allow_imports <config-allow_imports>`
     - Also allow importing ``NAME`` (``pkg`` or ``pkg.*``) on top of the standard library. Repeatable.

   * - .. _cli-deny-import:

       ``--deny-import NAME``
     - :ref:`deny_imports <config-deny_imports>`
     - Never import ``NAME``; wins over allowed names. Repeatable.

   * - .. _cli-import-timeout:

       ``--import-timeout SECONDS``
     - :ref:`import_timeout <config-import_timeout>`
     - Stop with exit code 2 when one module takes longer to import.

   * - .. _cli-isolate-imports:

       ``--isolate-imports``, ``--no-isolate-imports``
     - :ref:`isolate_imports <config-isolate_imports>`
     - Import each module in a child process first; one that exceeds the timeout is stubbed from source instead of stopping the run.

   * - .. _cli-include-private:

       ``--include-private``, ``--no-include-private``
     - :ref:`include_private <config-include_private>`
     - Stub names starting with ``_``.

   * - .. _cli-keep-used-private:

       ``--keep-used-private``, ``--no-keep-used-private``
     - :ref:`keep_used_private <config-keep_used_private>`
     - Keep private class members that other modules of the package read (the default).

   * - .. _cli-no-respect-all:

       ``--respect-all``, ``--no-respect-all``
     - :ref:`respect_all <config-respect_all>`
     - Stub only the names ``__all__`` lists, when it is defined (the default); ``--no-respect-all`` stubs every public name.

   * - .. _cli-include-docstrings:

       ``--include-docstrings``, ``--no-include-docstrings``
     - :ref:`include_docstrings <config-include_docstrings>`
     - Use docstrings as stub bodies.

   * - .. _cli-infer-types:

       ``--infer-types``, ``--no-infer-types``
     - :ref:`infer_types <config-infer_types>`
     - Fill missing types from NumPy, Google or Sphinx docstrings.

   * - .. _cli-default-inference:

       ``--default-inference {source,all}``
     - :ref:`default_inference <config-default_inference>`
     - Type unannotated parameters from their defaults in Python functions only, or in compiled callables too.

   * - .. _cli-array-metadata:

       ``--array-metadata``, ``--no-array-metadata``
     - :ref:`array_metadata <config-array_metadata>`
     - Keep nanobind array shape, order and device.

   * - .. _cli-no-forward-kwargs:

       ``--forward-kwargs``, ``--no-forward-kwargs``
     - :ref:`forward_kwargs <config-forward_kwargs>`
     - Expand ``**kwargs`` into the parameters it forwards to (the default); ``--no-forward-kwargs`` keeps it as written.

   * - .. _cli-no-forward-args:

       ``--forward-args``, ``--no-forward-args``
     - :ref:`forward_args <config-forward_args>`
     - Expand ``*args`` into the positional parameters it forwards to (the default); ``--no-forward-args`` keeps it as written.

   * - .. _cli-no-types-from-base:

       ``--types-from-base``, ``--no-types-from-base``
     - :ref:`types_from_base <config-types_from_base>`
     - Give untyped method overrides the types of the method they override (the default); ``--no-types-from-base`` leaves them untyped.

   * - .. _cli-forward-docs:

       ``--forward-docs``, ``--no-forward-docs``
     - :ref:`forward_docs <config-forward_docs>`
     - Add the descriptions of expanded parameters to the docstring (the default).

   * - .. _cli-forward-docs-limit:

       ``--forward-docs-limit N``
     - :ref:`forward_docs_limit <config-forward_docs_limit>`
     - Most forwarded entries added to one docstring before a See Also reference replaces them.

   * - .. _cli-union-style:

       ``--union-style {modern,legacy}``
     - :ref:`union_style <config-union_style>`
     - ``X | None`` or ``Optional[X]``.

   * - .. _cli-alias-style:

       ``--alias-style {legacy,pep695,auto}``
     - :ref:`alias_style <config-alias_style>`
     - ``X: TypeAlias = ...``, ``type X = ...`` or automatic.

   * - .. _cli-version-branches:

       ``--version-branches {emit,resolve}``
     - :ref:`version_branches <config-version_branches>`
     - Copy ``sys.version_info`` / ``sys.platform`` branches into the stub, or keep only this interpreter's branch.

   * - .. _cli-overridden-final:

       ``--overridden-final {drop,keep}``
     - :ref:`overridden_final <config-overridden_final>`
     - Drop the ``Final`` of an overridden class attribute with a warning, or keep it.

   * - .. _cli-line-length:

       ``--line-length N``
     - :ref:`line_length <config-line_length>`
     - Columns a ``def`` may use on one line before its parameters wrap.

   * - .. _cli-target-python:

       ``--target-python X.Y``
     - :ref:`target_python <config-target_python>`
     - Oldest Python the stubs must import on. A version older than 3.10 prints a warning.

   * - .. _cli-merge:

       ``--merge {auto,always,never}``
     - :ref:`merge <config-merge>`
     - Merge into existing stubs: ``auto`` (the default) only into stubs with ``# stubpy:`` markers, ``always`` into every stub, ``never`` overwrites them even when they have markers. *(no effect on render)*

   * - .. _cli-prune:

       ``--prune``, ``--no-prune``
     - :ref:`prune <config-prune>`
     - Remove (``generate``) or report (``check``) stubs no module produced; git-tracked stubs are kept. *(no effect on render)*

   * - .. _cli-typecheck:

       ``--typecheck``, ``--no-typecheck``
     - :ref:`typecheck <config-typecheck>`
     - Type-check the stubs with mypy (or pyright); each error is a WARNING. *(no effect on render)*

   * - .. _cli-cache:

       ``--cache``, ``--no-cache``
     - :ref:`cache <config-cache>`
     - Reuse the stubs of modules unchanged since the last run. *(no effect on render)*

   * - .. _cli-cache-dir:

       ``--cache-dir PATH``
     - :ref:`cache_dir <config-cache_dir>`
     - Folder of the run cache, relative to the working folder. *(no effect on render)*

   * - .. _cli-stub-package:

       ``--stub-package``, ``--no-stub-package``
     - :ref:`stub_package <config-stub_package>`
     - Write ``<OUT>/<pkg>-stubs/``, a stub-only distribution. Needs ``-o``. *(no effect on render)*

   * - .. _cli-exclude:

       ``--exclude PATTERN``
     - :ref:`exclude <config-exclude>`
     - Pattern of files or folders to skip, replacing the defaults. Repeatable. *(no effect on render)*

   * - .. _cli-extend-exclude:

       ``--extend-exclude PATTERN``
     - :ref:`extend_exclude <config-extend_exclude>`
     - Pattern to skip on top of the defaults. Repeatable. *(no effect on render)*

   * - .. _cli-show-excluded:

       ``--show-excluded``
     - 
     - List every skipped file and the pattern that matched. *(no effect on render)*

   * - .. _cli-config:

       ``--config PATH``
     - 
     - Read the options from this ``stubpy.toml`` or ``pyproject.toml`` instead of searching for one.

   * - .. _cli-no-config:

       ``--no-config``
     - 
     - Ignore ``stubpy.toml`` and ``[tool.stubpy]``.

   * - .. _cli-verbose:

       ``-v``, ``--verbose``, ``--no-verbose``
     - :ref:`verbose <config-verbose>`
     - Print every diagnostic, INFO included.

   * - .. _cli-strict:

       ``--strict``, ``--no-strict``
     - :ref:`strict <config-strict>`
     - Count warnings as failures.

   * - .. _cli-quiet:

       ``-q``, ``--quiet``
     - 
     - Print errors only.

Defaults are listed with each key in :doc:`config`.

``docstrings`` options
----------------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Option
     - Effect
   * - ``list`` / ``sync`` / ``check`` / ``verify``
     - Print each module and its stub; write the docstrings; report stale stubs; report names
       and parameters that differ. Each has its own help: ``stubpy docstrings sync --help``.
   * - ``STUB ...``
     - ``.pyi`` files or folders. Without STUB or ``-m``, the ``[tool.stubpy.docstrings]``
       table is used.
   * - ``-m MODULE``, ``--module MODULE``
     - Dotted module to read docstrings from. Repeatable.
   * - ``--no-config``
     - Ignore ``stubpy.toml`` and ``[tool.stubpy]``.
   * - ``-q``, ``--quiet``
     - Print errors only.

What is printed
---------------

Each line starts with a lower-case label: ``wrote`` (a new or changed stub; one already on disk
with the same text is left untouched and only counted as unchanged), ``would write`` (``--dry-run``),
``removed`` and ``orphan`` (``--prune``), ``stale`` and ``missing`` (``check``) on stdout;
``failed``, ``failed (strict)`` (a warning under ``--strict``), ``skipped`` and ``warning`` on
stderr, followed by the diagnostics. ``--verbose`` prints every diagnostic and ``-q`` errors
only. The run ends with one summary line, the same shape for every command:

.. code-block:: text

   Generated 2 stubs, 0 failed, 1 skipped (# stubpy: ignore).
   Generated 881 stubs (879 unchanged), 0 failed.
   Would write 1 stub, 0 failed.
   Checked 3 stubs: 1 stale, 1 missing, 0 failed.
   Run 'stubpy generate' with the same arguments to update them; add --diff to see the changes

Modules that get no stub without failing are counted as skipped with the reason: a
``# stubpy: ignore`` directive, syntax newer than the running Python, or an existing stub that
was kept. A mistyped command (``stubpy chek``) is reported with the closest command name,
unless the word is an existing path or an importable module.

.. code-block:: console

   $ stubpy render broken.py
   failed broken.py
       [ERROR] broken.py: Source does not parse on this Python version: SyntaxError: invalid syntax (broken.py, line 3)
   $ echo $?
   1

A module that cannot be imported is not an error: it is stubbed from the source with a WARNING
(see :doc:`../guides/imports`). A file that does not parse is an ERROR. A file written with
syntax newer than the running Python (a ``type`` statement or ``def f[T]`` on 3.11,
``except*`` on 3.10) is skipped with a WARNING instead, shown as ``skipped <path>``; it is not
written and does not fail the run. A stub whose ``# stubpy:`` markers are malformed fails its
module and is left untouched; fix the markers, or run with ``--merge never`` to overwrite it. Exit codes are in :doc:`exit-codes`.

Examples
--------

.. code-block:: console

   $ stubpy mod.py                              # write mod.pyi next to mod.py
   $ stubpy src/mypkg -o stubs                  # write stubs/mypkg/**/*.pyi
   $ stubpy src --extend-exclude tests
   $ stubpy mypkg.core -o stubs                 # by module name
   $ stubpy check src/mypkg -o stubs --diff
   $ stubpy render mypkg.core --imports none
   $ stubpy --merge always                      # targets from [tool.stubpy]
