Guides
======

One page per task, in the order you are likely to need them.

* :doc:`/guides/first-stubs`: stub a package, point mypy and pyright at the stubs, ship them.
* :doc:`/guides/ci`: fail CI or a commit when a stub is stale.
* :doc:`/guides/configure`: put the options in ``pyproject.toml`` or ``stubpy.toml``.
* :doc:`/guides/imports`: decide what stubpy may import, and what happens when an import fails.
* :doc:`/guides/incremental`: keep your manual edits when stubs are regenerated.
* :doc:`/guides/compiled`: stub C API, Cython, pybind11 and nanobind modules.
* :doc:`/guides/output`: union and alias style, line length, version branches.
* :doc:`/guides/hints`: fill in signatures and types introspection cannot see.
* :doc:`/guides/stub-packages`: publish stubs as their own ``<pkg>-stubs`` distribution.
* :doc:`/guides/forwarding`: what ``*args`` / ``**kwargs`` expansion covers.
* :doc:`/guides/extending`: custom annotation handlers, forwarding targets and stub hooks.
* :doc:`/guides/troubleshooting`: symptoms, causes and fixes.

.. toctree::
   :hidden:
   :maxdepth: 1

   /guides/first-stubs
   /guides/ci
   /guides/configure
   /guides/imports
   /guides/incremental
   /guides/compiled
   /guides/output
   /guides/hints
   /guides/stub-packages
   /guides/forwarding
   /guides/extending
   /guides/troubleshooting
