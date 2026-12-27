Control what stubpy imports
===========================

After this page you can decide which modules stubpy may import while it stubs your code, stub
without running anything, and keep a hanging import from stopping the run.

Tutorial lessons: :doc:`../tutorial/03_source_and_runtime/01_import_policies/index` and :doc:`../tutorial/03_source_and_runtime/03_project_stub_without_running_code/index`.

By default stubpy parses the source *and* imports each module, then uses whichever says more
(see :doc:`../explanation/source-and-runtime`). Importing runs the module's top-level code:

.. code-block:: python

   # sidefx.py
   print("importing sidefx")

   def f(x: int) -> int:
       return x

.. code-block:: console

   $ stubpy render sidefx.py                  # prints "importing sidefx" first
   $ stubpy render sidefx.py --imports none   # nothing is printed by the module

Run in the right environment
----------------------------

Because the modules are imported, run stubpy where your package and its dependencies are
installed: your project's virtual environment, or a CI job that installs the project. A tool
install needs the package added (``pipx inject stubpy mypkg``, ``uvx --with mypkg stubpy``);
see :doc:`../start/installation`. For a package, stubpy puts the package root on ``sys.path``
for the run and restores it afterwards.

Import policy
-------------

:ref:`imports <config-imports>`, :ref:`allow_imports <config-allow_imports>` and
:ref:`deny_imports <config-deny_imports>` set which modules may be imported:

.. list-table::
   :header-rows: 1
   :widths: 28 72

   * - ``imports``
     - Meaning
   * - ``"all"`` (default)
     - Any module may be imported.
   * - ``"stdlib"``
     - Only the standard library.
   * - ``"none"``
     - Nothing is imported or executed; the stub comes from the source alone.

``allow_imports`` (``--allow-import``) lists names allowed on top of the standard library:
``allow_imports = ["mypkg", "numpy"]`` imports the standard library and those names only.
It narrows ``"all"`` to that set; with ``imports = "none"`` nothing is imported still. Before
1.28.0 this was written as a list in ``imports``; that is now an error naming ``allow_imports``.

``deny_imports`` lists names that are never imported, whatever ``imports`` says; deny wins over
allow. A name is a dotted module name: ``pkg`` covers ``pkg`` and its submodules, and ``pkg.*``
means the same. The parents of an allowed name are allowed too, since importing ``pkg.sub``
needs ``pkg``.

.. tab-set::

   .. tab-item:: pyproject.toml

      .. code-block:: toml

         [tool.stubpy]
         allow_imports = ["mypkg"]       # the standard library and mypkg, nothing third-party
         deny_imports  = ["mypkg.gui"]

   .. tab-item:: CLI

      .. code-block:: console

         $ stubpy src/mypkg --allow-import mypkg --deny-import mypkg.gui
         $ stubpy src/mypkg --no-import       # same as --imports none

   .. tab-item:: Python

      .. code-block:: python

         stubpy.render("mod.py", config=stubpy.Config(imports="none"))

While a module loads, a ``sys.meta_path`` guard refuses every module outside the policy,
whether the target imports it directly or through another import, compiled extensions
included. The policy covers the targets themselves: with ``"stdlib"`` your own package is not
imported either, so use ``allow_imports = ["mypkg"]`` to import it and nothing third-party. Modules
already imported before the run are not affected, and the guard is removed afterwards.

A target whose import is blocked, directly or through one of its imports, is stubbed from its
source with an INFO diagnostic:

.. code-block:: text

   [INFO] (import) ext.py: Import blocked by stubpy import policy: mypkg.ext; stubbing from the source

.. warning::

   The policy limits import-time side effects. It is not a security sandbox: code that is
   imported can still do anything, and a module that is allowed can import what it likes from
   the allowed set. A target's own code runs until it reaches a blocked import. Do not run
   stubpy on untrusted code.

Use a narrower policy for applications with import-time side effects, modules whose
dependencies are not installed, and CI or pre-commit environments that do not install the
project's dependencies.

Stubbing without importing
--------------------------

With ``--no-import`` (``imports = "none"``) the stub comes from the source alone. Forwarding,
aliases, defaults and version branches all still work; ``**kwargs`` is followed through the
package's sources, and into installed packages by reading their source (or bundled ``.pyi`` /
``<name>-stubs``) without importing them. What it cannot do:

* Compiled extension modules can only be stubbed by importing them, except through a same-stem
  ``.pyx`` or their C sources (see :doc:`compiled`). Named directly they are an ERROR; found in a
  folder they give a WARNING and no stub.
* Code generated at import time (classes built in a loop, ``setattr`` on the module) is not in
  the source.
* A third-party base class that cannot be found on disk stops the walk up the MRO.
  Standard-library and builtin callees (``open``, ``subprocess.run``, ``json.dumps``) resolve
  either way.
* Evaluated defaults and types give way to the expression as written.
* :doc:`extending` handlers and forwarding resolvers need live objects and are not used.

Imports that hang
-----------------

A module that blocks while it is imported would stop the run. Three things guard against it:

* ``sys.stdin`` is empty while a target module runs, so ``input()`` or ``sys.stdin.read()`` at
  import time gets end-of-file (``EOFError`` for ``input()``) instead of waiting.
* :ref:`import_timeout <config-import_timeout>` limits how long one module may take. A stuck
  import cannot be interrupted safely, so when the limit passes stubpy prints which file it was
  importing, the likely causes (waiting for input, the network or a lock, an endless loop) and
  the stack of every thread, then exits with code 2. Stubs already written stay on disk. Raise
  the limit for slow imports, set it to ``0`` to disable it, or use ``--no-import``.
* :ref:`isolate_imports <config-isolate_imports>` keeps one stuck module from ending the run. Each module is
  first imported in a child process with the same timeout; when the child does not finish in
  time it is killed, and that module is stubbed from its source with a WARNING. Every module is
  imported twice, so turn it on for packages with modules that hang, not by default. Pyodide
  cannot start processes, so there it does nothing.

.. code-block:: toml

   [tool.stubpy]
   import_timeout = 60
   isolate_imports = true

Failed imports
--------------

When a module cannot be imported, stubpy stubs that module from its source and records a
WARNING; the other modules are unaffected.

.. code-block:: python

   # broken.py
   import not_installed_pkg

   def f(x: int) -> int: ...

.. code-block:: console

   $ stubpy render broken.py
   warning broken.py
       [WARNING] broken.py: Import failed, falling back to source analysis: ModuleNotFoundError: No module named 'not_installed_pkg'; install what it needs, or skip imports with --no-import (imports = "none")
   def f(x: int) -> int: ...

``stubpy generate`` counts such modules after its summary (``Generated 12 stubs, 0 failed. 2
modules stubbed from source only: import failed.``); modules the policy kept out are counted the
same way. With ``--strict`` the warning fails the run. Install the missing dependency, or set a
policy that leaves the module out, to make the warning go away.

See also: :doc:`../explanation/source-and-runtime`, :doc:`troubleshooting`,
:doc:`../reference/config`.
