Generate stubs for your package
===============================

After this page you can stub a whole package, point mypy and pyright at the stubs, and ship
them with your wheel.

Tutorial lessons: :doc:`../tutorial/01_basics/02_a_whole_package/index` and :doc:`../tutorial/01_basics/04_project_a_small_library/index`.

.. code-block:: console

   $ stubpy src/mypkg -o stubs
   wrote stubs/mypkg/__init__.pyi
   wrote stubs/mypkg/core.pyi
   Generated 2 stubs, 0 failed.

Targets
-------

``stubpy`` (short for ``stubpy generate``) takes one or more targets:

* a ``.py`` file: ``stubpy src/mypkg/core.py``;
* a folder, searched recursively; a package folder uses its ``__init__.py``;
* a quoted glob: ``stubpy "src/**/*.py"`` (stubpy expands it even when the shell does not);
* a dotted module name: ``stubpy mypkg.core``. It must be importable: installed, or on
  ``sys.path``. ``-m mypkg.core`` says the same explicitly.

With no target, stubpy uses ``targets`` and ``modules`` from the config file (see
:doc:`configure`). A folder skips hidden folders, build output and files Python cannot import;
:ref:`exclude <config-exclude>` changes that.

Where the stubs go
------------------

:ref:`-o / --output-dir <cli-output>` decides:

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - ``-o`` value
     - Result
   * - ends in ``.pyi``, one file target
     - that exact file
   * - any other path
     - a stub root: ``src/mypkg/core.py`` becomes ``<OUT>/mypkg/core.pyi`` and every package
       gets an ``__init__.pyi``
   * - not given
     - ``output_dir`` from the config, else each stub next to its source

A ``.pyi`` output with several targets is a usage error. The stub root mirrors the import
paths, not the folders on disk, so a ``src/`` layout gives ``stubs/mypkg/...``:

.. code-block:: text

   stubs/
       mypkg/
           __init__.pyi
           core.pyi
           io/
               __init__.pyi
               parser.pyi

Preview a run without writing with ``--dry-run`` (add ``--diff`` for the changes), and print
one module's stub with ``render``:

.. code-block:: console

   $ stubpy src/mypkg -o stubs --dry-run --diff
   $ stubpy render mypkg.core

Point type checkers at the stubs
--------------------------------

A stub root outside the package is not found on its own. Tell the type checker where it is:

.. tab-set::

   .. tab-item:: mypy

      .. code-block:: toml

         # pyproject.toml
         [tool.mypy]
         mypy_path = "stubs"

   .. tab-item:: pyright

      .. code-block:: toml

         # pyproject.toml
         [tool.pyright]
         stubPath = "stubs"

Stubs written next to the sources (no ``-o``) need no setting: a ``.pyi`` beside a ``.py``
takes its place.

Commit the stubs
----------------

Stubs are source: commit them, review their diffs, and let :doc:`ci` fail when one is out of
date. To regenerate with the same options every time, put the targets and the stub root in
the config:

.. code-block:: toml

   [tool.stubpy]
   targets    = ["src/mypkg"]
   output_dir = "stubs"

Then ``stubpy`` and ``stubpy check`` need no arguments.

Ship the stubs in your wheel
----------------------------

To give your users the stubs, write them next to the sources and add an empty ``py.typed``
marker (:pep:`561`):

.. code-block:: console

   $ stubpy src/mypkg
   $ touch src/mypkg/py.typed

Then make sure the build includes ``*.pyi`` and ``py.typed``. hatchling and flit include every
file in the package; with setuptools list them:

.. code-block:: toml

   [tool.setuptools.package-data]
   mypkg = ["py.typed", "*.pyi", "**/*.pyi"]

To ship the stubs as a separate distribution instead, see :doc:`stub-packages`.

From Python
-----------

:func:`stubpy.generate` takes the same targets and output; :func:`stubpy.render` returns one
stub as a :class:`~stubpy.StubResult` without writing it:

.. code-block:: python

   import stubpy

   report = stubpy.generate("src/mypkg", "stubs")
   result = stubpy.render("src/mypkg/core.py")
   print(result.text)
   print(result.ok, result.diagnostics)

A module that fails to load gives a result with ``ok == False`` and an ERROR diagnostic; it
does not raise.

See also: :doc:`ci`, :doc:`configure`, :doc:`../reference/cli`.
