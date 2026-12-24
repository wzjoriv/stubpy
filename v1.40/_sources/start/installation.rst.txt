Installation
============

stubpy imports the modules it stubs, so install it in your package's environment, the one
that has its dependencies:

.. tab-set::
   :sync-group: installer

   .. tab-item:: pip
      :sync: pip

      .. code-block:: console

         $ pip install stubpy

   .. tab-item:: uv
      :sync: uv

      .. code-block:: console

         $ uv add --dev stubpy

It needs Python 3.10 or newer and has no dependencies of its own.

As a standalone tool
--------------------

A tool install has an environment of its own, without your package in it. Add the package to
that environment, or run stubpy on the source alone:

.. tab-set::
   :sync-group: tool

   .. tab-item:: pipx
      :sync: pipx

      .. code-block:: console

         $ pipx install stubpy
         $ pipx inject stubpy mypkg                     # so stubpy can import mypkg
         $ stubpy src/mypkg -o stubs

   .. tab-item:: uvx
      :sync: uvx

      .. code-block:: console

         $ uvx --with mypkg stubpy src/mypkg -o stubs   # one-off run, nothing installed

   .. tab-item:: Source only
      :sync: none

      .. code-block:: console

         $ uvx stubpy src/mypkg -o stubs --no-import    # nothing imported

``--no-import`` reads the source without running it; see :doc:`../guides/imports` for what
that gives up.

Check the install:

.. parsed-literal::

   $ stubpy --version
   stubpy |release|

``python -m stubpy`` runs the same command.

Supported runtimes
------------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Runtime
     - Tested in CI
   * - CPython
     - 3.10 to 3.15 on Linux; the oldest and newest also on Windows and macOS
   * - CPython free-threaded
     - 3.14t (GIL disabled)
   * - PyPy
     - 3.11
   * - GraalPy
     - 25 (Python 3.13)
   * - Pyodide
     - WebAssembly, in the browser or Node

Next: :doc:`quickstart`.
