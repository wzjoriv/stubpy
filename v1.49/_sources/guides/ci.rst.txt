Check stubs in CI and pre-commit
================================

After this page a pull request or a commit fails when a committed stub no longer matches its
source, and shows why.

Tutorial lesson: :doc:`../tutorial/04_in_a_project/03_check_in_ci/index`.

``stubpy check`` builds every stub in memory, compares it with the file on disk, writes nothing
and sets the exit code. A stub that does not exist yet counts as stale.

.. code-block:: console

   $ stubpy check --diff
   stale stubs/mypkg/core.pyi
   --- a/stubs/mypkg/core.pyi
   +++ b/stubs/mypkg/core.pyi
   @@ -1,3 +1,4 @@
    class Client:
        def __init__(self, host: str, port: int = 80) -> None: ...
        def get(self, path: str) -> bytes: ...
   +    def close(self) -> None: ...
   Checked 2 stubs: 1 stale, 0 failed.
   Run 'stubpy generate' with the same arguments to update them
   $ echo $?
   1

With no arguments ``check`` acts on the ``targets`` and ``modules`` of the config file, so the
same file drives ``generate`` and ``check``. The exit codes are listed in
:doc:`../reference/exit-codes`.

GitHub Actions
--------------

.. code-block:: yaml

   # .github/workflows/stubs.yml
   name: Stubs
   on: [push, pull_request]

   jobs:
     stubs:
       runs-on: ubuntu-latest
       steps:
         - uses: actions/checkout@v4
         - uses: actions/setup-python@v5
           with:
             python-version: "3.12"
         - run: pip install -e . stubpy
         - run: stubpy check --diff

The project is installed so that stubpy can import it (see :doc:`imports`). The step fails, and
prints the diff, when a committed stub no longer matches the source.

pre-commit
----------

The repository ships two hooks. Both ignore the file names pre-commit passes and act on the
configured targets; set ``args`` to name targets instead.

.. list-table::
   :header-rows: 1
   :widths: 24 30 46

   * - Hook id
     - Runs
     - Use
   * - ``stubpy-check``
     - ``stubpy check --diff``
     - Fail the commit when a stub is stale, and show why.
   * - ``stubpy-generate``
     - ``stubpy generate --quiet``
     - Rewrite the stubs; the commit stops when a stub changed, so you can stage the result.

.. code-block:: yaml

   # .pre-commit-config.yaml
   repos:
     - repo: https://github.com/wzjoriv/stubpy
       rev: 1.49.0
       hooks:
         - id: stubpy-check

pre-commit runs hooks in an environment of their own, without your dependencies. List them,
or stub from the source alone:

.. code-block:: yaml

       hooks:
         - id: stubpy-check
           args: [--imports, none]
           additional_dependencies: [numpy]     # only if you keep the import

Stricter checks
---------------

:ref:`--prune <cli-prune>`
   Also counts stubs that no module produces any more (left behind when a module is moved or
   split) as stale; ``generate --prune`` removes them. Stubs tracked by git are kept.

:ref:`--typecheck <cli-typecheck>`
   Also runs mypy (or pyright, when mypy is not installed) over the stubs and reports each error
   as a WARNING on its stub.

:ref:`--strict <cli-strict>`
   Counts warnings as failures, including a module whose import failed and was stubbed from
   source.

.. code-block:: console

   $ stubpy check --typecheck --strict
   failed (strict) stubs/mypkg/core.pyi
       [WARNING] core.pyi: mypy: line 4: Name "Session" is not defined [name-defined]
   Checked 2 stubs: 0 stale, 1 failed. 1 type error in the stubs.

When check fails
----------------

Run ``generate`` with the same options and commit the result:

.. code-block:: console

   $ stubpy
   $ git add stubs && git commit -m "Update stubs"

If the diff is not what you expect, the stub on disk may have been edited by hand: wrap your
edits in markers (:doc:`merge`) so regenerating keeps them. A check that passes locally
and fails in CI usually means CI cannot import something; see :doc:`troubleshooting`.

Large projects
--------------

:ref:`--cache <cli-cache>`
   Reuses the stub of every module unchanged since the last run, from ``.stubpy_cache/``. A
   module is stubbed again when it, or a module of the project it imports, changes; a run
   with no changes reads no source, so ``stubpy generate --cache`` is quick enough for a git
   ``post-merge`` or ``post-checkout`` hook. Cache that folder between CI runs; clear it after
   upgrading a dependency the stubs import.

:ref:`--isolate-imports <cli-isolate-imports>`
   Imports each module in a child process first, so one that hangs is stubbed from source
   instead of stopping the run. Slower; use it when a module hangs on import.

:ref:`--exclude / --extend-exclude <cli-exclude>`
   Skip folders you do not want stubbed, such as tests or vendored code.

.. code-block:: console

   $ stubpy check --cache --extend-exclude tests

From Python
-----------

:func:`stubpy.check` returns a :class:`~stubpy.Report`:

.. code-block:: python

   import stubpy

   report = stubpy.check(config=stubpy.load_config())
   for path in report.stale:
       print("stale", path)
   raise SystemExit(0 if report.ok else 1)

``report.ok`` is ``True`` when nothing is stale and nothing failed. With ``strict`` a module
that raised warnings counts as failed.

See also: :doc:`../reference/exit-codes`, :doc:`merge`, :doc:`troubleshooting`.
