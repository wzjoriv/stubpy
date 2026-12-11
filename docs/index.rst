stubpy
======

**stubpy** generates ``.pyi`` stub files for Python modules and packages. When a function
takes ``**kwargs`` or ``*args`` and passes them on, stubpy traces them back to the function
they are forwarded to (*back-tracing*) and writes that function's parameters into the stub, so
editors and type checkers see the real signature. It uses only the standard library.

.. code-block:: python

   # shapes.py
   class Shape:
       def __init__(self, color: str = "black", opacity: float = 1.0): ...


   class Rect(Shape):
       def __init__(self, width: float, height: float, **kwargs):
           super().__init__(**kwargs)

.. code-block:: console

   $ pip install stubpy
   $ stubpy render shapes.py

.. code-block:: python

   class Shape:
       def __init__(self, color: str = "black", opacity: float = 1.0) -> None: ...

   class Rect(Shape):
       def __init__(
           self,
           width: float,
           height: float,
           *,
           color: str = "black",
           opacity: float = 1.0,
       ) -> None: ...

``Rect.__init__`` lists ``color`` and ``opacity``, found by following ``super().__init__``
up the class's MRO (method resolution order: the classes Python searches for a method, from
the class to its bases).

What you get
------------

* ``*args`` and ``**kwargs`` expanded into the parameters they are forwarded to, through base
  classes, ``cls(...)``, ``self.method(...)``, plain functions and wrappers.
* Source and runtime together: the source is parsed and the module imported, and each symbol
  takes the better answer; an import policy limits what runs, down to nothing.
* Aliases, defaults and ``sys.version_info`` branches kept as written.
* Whole packages, compiled extensions (C API, Cython, pybind11, nanobind) and stub-only
  distributions.
* ``stubpy check`` for CI, and markers that keep your manual edits when stubs are regenerated.

Where next
----------

* :doc:`start/installation`: install it into the environment of the code you stub.
* :doc:`start/quickstart`: your first stub in one command.
* :doc:`sections/guides`: one page per task, from a first package to CI.
* :doc:`reference/cli` and :doc:`reference/config`: every flag and every key.

.. toctree::
   :hidden:
   :caption: Get started

   start/installation
   start/quickstart
   start/examples

.. toctree::
   :hidden:
   :caption: Guides
   :maxdepth: 2

   sections/generating
   sections/forwarding
   sections/better-stubs
   sections/workflows
   sections/compiled-extending

.. toctree::
   :hidden:
   :caption: Concepts
   :maxdepth: 2

   explanation/source-and-runtime
   explanation/architecture
   explanation/comparison

.. toctree::
   :hidden:
   :caption: Reference

   reference/cli
   reference/config
   reference/exit-codes
   reference/api/index

.. toctree::
   :hidden:
   :caption: Project

   contributing
   GitHub <https://github.com/wzjoriv/stubpy>
