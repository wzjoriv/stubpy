Quickstart
==========

Install stubpy in the environment of your package (see :doc:`installation`):

.. code-block:: console

   $ pip install stubpy

Take a package with one module:

.. code-block:: python

   # src/mypkg/core.py
   class Client:
       def __init__(self, host: str, port: int = 80): ...

       def get(self, path: str) -> bytes: ...

Generate
--------

.. tab-set::

   .. tab-item:: CLI

      .. code-block:: console

         $ stubpy src/mypkg -o stubs
         wrote stubs/mypkg/__init__.pyi
         wrote stubs/mypkg/core.pyi
         Generated 2 stubs, 0 failed.

   .. tab-item:: Python

      .. code-block:: python

         import stubpy

         report = stubpy.generate("src/mypkg", "stubs")
         print(report.summary())      # Generated 2 stubs, 0 failed.

``stubs/mypkg/core.pyi``:

.. code-block:: python

   class Client:
       def __init__(self, host: str, port: int = 80) -> None: ...
       def get(self, path: str) -> bytes: ...

Each module lands at its import path under ``stubs/``, and every package gets an
``__init__.pyi``. Without ``-o`` each stub is written next to its source.

Forwarded keyword arguments
---------------------------

The point of stubpy: a function that passes ``**kwargs`` on gets the parameters of the
function it passes them to.

.. code-block:: python

   # src/mypkg/net.py
   def connect(host: str, port: int = 80, *, timeout: float = 5.0) -> None: ...


   def fetch(url: str, **kwargs) -> bytes:
       connect("localhost", **kwargs)
       return b""

.. tab-set::

   .. tab-item:: CLI

      .. code-block:: console

         $ stubpy render src/mypkg/net.py

   .. tab-item:: Python

      .. code-block:: python

         print(stubpy.render("src/mypkg/net.py").text)

.. code-block:: python

   def connect(host: str, port: int = 80, *, timeout: float = 5.0) -> None: ...
   def fetch(url: str, *, port: int = 80, timeout: float = 5.0) -> bytes: ...

``host`` is left out because the call already binds it. ``render`` prints one stub and writes
nothing. :doc:`../guides/forwarding` shows every call shape that is followed.

Keep the stubs current
----------------------

``stubpy check`` writes nothing and exits ``1`` when a stub is missing or stale:

.. code-block:: console

   $ stubpy check src/mypkg -o stubs
   Checked 2 stubs: 0 stale, 0 failed.

:doc:`../guides/ci` runs it on every commit.

Next
----

* :doc:`../guides/first-stubs`: targets, the stub tree, type checkers and shipping the stubs.
* :doc:`examples`: a numbered path of runnable scripts and notebooks.
