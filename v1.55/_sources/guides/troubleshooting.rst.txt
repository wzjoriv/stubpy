Troubleshooting
===============

Each entry gives the symptom, its cause and the fix. ``--verbose`` prints every diagnostic,
INFO included, and is the first thing to try.

.. code-block:: console

   $ stubpy src/mypkg -o stubs --verbose

A module has no stub
--------------------

**Symptom.** A ``.py`` file has no ``.pyi``, or ``render`` prints nothing.

**Cause and fix.**

* The file has a ``# stubpy: ignore`` comment in its header: the summary counts it as
  ``1 skipped (# stubpy: ignore)``, and ``--verbose`` shows
  ``File skipped: '# stubpy: ignore' directive found``. Remove it if you want a stub; see
  :doc:`hints`.
* A folder target skipped it: hidden, under ``build`` or ``.venv``, or a name Python cannot
  import (``foo-bar.py``). ``--show-excluded`` names the pattern; see :ref:`what-gets-skipped`.
* The module is not public: with ``__all__`` only the names it lists are stubbed, and names
  starting with ``_`` are left out. See :ref:`respect_all <config-respect_all>` and
  :ref:`include_private <config-include_private>`.
* The file uses syntax newer than the running Python, and stubpy printed ``skipped <path>``
  with a WARNING such as ``the source uses a type parameter list, which needs Python 3.12``. Run
  stubpy with the newest Python the package supports.

"Import failed, falling back to source analysis"
------------------------------------------------

**Symptom.** A WARNING per module, and ``generate`` ends with ``N modules stubbed from source
only: import failed``.

**Cause.** stubpy could not import the module, usually because a dependency is not installed
in the environment stubpy runs in. The stub was made from the source alone, which can miss
inherited members of third-party bases and code generated at import time.

**Fix.** Run stubpy in the package's environment (see :doc:`imports`), or, if the source alone
is enough, pass ``--no-import`` (or set ``imports = "none"``) so the import is not attempted.

``stubpy check`` reports a stale or missing stub
-------------------------------------------------

**Symptom.** ``check`` prints ``stale <path>`` or ``missing <path>`` and exits 1.

**Cause.** The stub on disk differs from what ``generate`` would write now, or does not exist.

**Fix.** Run ``stubpy generate`` with the same arguments and commit the result; ``--diff`` shows
the changes first.

"left untouched" after a marker error
-------------------------------------

**Symptom.** ``failed <module>`` with an ERROR such as ``Manual end marker on line 3 closes the
generated block opened on line 1; the existing stub was left untouched``.

**Cause.** The stub's ``# stubpy:`` markers do not pair up, so stubpy cannot merge safely and
writes nothing.

**Fix.** Fix the markers (see :doc:`merge`), or run with ``--merge never`` to
overwrite the stub.

``Incomplete`` in the stub
--------------------------

**Symptom.** A type reads ``Incomplete`` (imported from ``_typeshed``). Either a WARNING says
``names the stub cannot bind were replaced: Gone, Missing``, or a module variable reads
``HOME: Incomplete`` with no warning.

**Cause.** With the warning, the source names something the stub has no import for, such as a
name created at runtime or imported in a way stubpy cannot follow. Rather than write a stub
that does not type-check, stubpy replaces each such name; the warning lists them. Without it,
the variable has no annotation and its value (``os.environ.get("HOME", "")``) says nothing
stubpy can read without running it: the module was not imported (:doc:`imports`), or its
runtime value is uninformative. The name is still declared, so code that uses it type-checks.

**Fix.** Annotate the variable (``HOME: str = os.environ.get("HOME", "")``), let stubpy import
the module, make a missing name importable from a public module, give a function a
:func:`~stubpy.hint.signature`, or override the definition in a manual block (:doc:`merge`).

The stub is stale in CI but not locally
---------------------------------------

**Symptom.** ``stubpy check`` passes on your machine and fails in CI, or the other way round.

**Cause.** The two runs see different inputs: a different Python (version branches with
``--version-branches resolve``, syntax skipped on an older Python), different installed
packages (a failed import gives a source-only stub), or different options (no config file
found, a flag given in one place only).

**Fix.** Run CI with the same Python and the same install as locally, keep the options in the
config file, and regenerate with ``stubpy`` and commit. See :doc:`ci`.

A type is wrong or an alias is expanded
---------------------------------------

**Symptom.** An annotation shows the alias's value (``bool | str``) instead of its name, or
the other way round.

**Cause.** An alias defined in a private module (``pkg._types``) that is not in that module's
``__all__`` is written as its value, because users of the stub cannot import it. Aliases from
public modules keep their names. See :doc:`hints`.

**Fix.** Export the alias from a public module, or list it in the private module's
``__all__``.

A run hangs while importing
---------------------------

**Symptom.** stubpy stops making progress on one module, or exits with code 2 after printing
which file it was importing and the stack of every thread.

**Cause.** The module waits at import time: for input, the network, a lock, or an endless
loop.

**Fix.** Lower :ref:`import_timeout <config-import_timeout>` so it fails sooner, turn on
:ref:`isolate_imports <config-isolate_imports>` so that module is stubbed from source and the run goes on, or
leave it out of the import policy with ``--deny-import``. See :doc:`imports`.

A merge error from markers
--------------------------

**Symptom.** An ERROR naming a line of an existing stub, and the stub is not rewritten.

**Cause.** A marker problem: a bare ``# stubpy: begin``, an end marker of the other kind or with
nothing open, a block indented differently from its begin marker, a manual block that does not
parse on its own, or a manual block that defines only some of the names one generated statement
binds.

**Fix.** Correct the line the error names; the rules are in :doc:`merge`. The file is
left exactly as it was until the merge succeeds.

See also: :doc:`../reference/exit-codes`, :doc:`imports`, :doc:`merge`.
