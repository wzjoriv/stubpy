Tutorial
========

The :doc:`course <../tutorial/index>` teaches stubpy in nineteen short lessons: a first stub and a whole
package, forwarded ``*args`` and ``**kwargs``, source and runtime, stubs in a project and in CI, and compiled
code, extensions and stub packages. Each chapter ends with a project that puts its lessons together.

**Start here:** :doc:`../tutorial/01_basics/01_first_stub/index`.

Every lesson is a folder in the repository's `tutorial/ <https://github.com/wzjoriv/stubpy/tree/main/tutorial>`_
with a script and a notebook of the same name; the pages in the Tutorial section show each step with its
output. To run one, clone the repository and run the script from its folder, for example
``cd tutorial/01_basics/01_first_stub && python first_stub.py``. Lessons work in a new temporary folder.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Chapter
     - You will learn
   * - :doc:`../tutorial/01_basics/index`
     - render a module, stub a package, where each type comes from, docstrings and a first check
   * - :doc:`../tutorial/02_forwarding/index`
     - ``**kwargs`` through ``super()``, factories and wrappers, hints where forwarding stops
   * - :doc:`../tutorial/03_source_and_runtime/index`
     - import policies, version branches and aliases, stubs without running any code
   * - :doc:`../tutorial/04_in_a_project/index`
     - ``[tool.stubpy]``, manual blocks that survive regeneration, stale stubs in CI and pre-commit
   * - :doc:`../tutorial/05_advanced/index`
     - Cython sources, docstrings for hand-written stubs, custom annotations, stub-only packages
