Concepts
========

How stubpy works, for when you want to know why a stub looks the way it does.

* :doc:`/explanation/source-and-runtime`: what comes from the source, what from the imported
  module, and how the two are merged.
* :doc:`/explanation/forwarding-advanced`: how the body of a function (``pop``, reading a key,
  literal branches, ``replace``) shapes a forwarded signature.
* :doc:`/explanation/architecture`: the pipeline and the package layout.
* :doc:`/explanation/comparison`: stubpy next to ``stubgen``, pyright and the binding stub
  generators.

.. toctree::
   :hidden:
   :maxdepth: 1

   /explanation/source-and-runtime
   /explanation/forwarding-advanced
   /explanation/architecture
   /explanation/comparison
