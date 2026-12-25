Extend stubpy
=============

:mod:`stubpy.extend` is the advanced namespace: annotation handlers, the run context, the
symbol table, harvesting and diagnostics. Its API is less settled than the one in
:doc:`../reference/api/index`.

Tutorial lesson: :doc:`../tutorial/05_advanced/03_custom_annotations/index`.

Custom annotation handlers
--------------------------

An annotation written as a call, such as a validator library's ``Validated(int)``, is not a type
expression, so a stub cannot keep its text. stubpy writes the live object instead, and a handler
turns that object into stub text.

.. code-block:: python

   # vlib.py
   class Validated:
       def __init__(self, inner_type):
           self.inner_type = inner_type

   # service.py
   from vlib import Validated

   def clamp(value: Validated(int), lo: Validated(float) = 0.0) -> int: ...

Without a handler, ``stubpy render service.py`` cannot write ``Validated(int)`` and says
``Incomplete``; the default still gives ``lo`` a type:

.. code-block:: python

   from _typeshed import Incomplete

   def clamp(value: Incomplete, lo: float = 0.0) -> int: ...

Register one, then render from Python:

.. code-block:: python

   import stubpy
   from stubpy.extend import annotation_to_str, register_annotation_handler

   from vlib import Validated


   @register_annotation_handler(lambda a: isinstance(a, Validated))
   def _validated(annotation, ctx):
       return f"Validated[{annotation_to_str(annotation.inner_type, ctx)}]"


   print(stubpy.render("service.py").text)

.. code-block:: python

   from vlib import Validated

   def clamp(value: Validated[int], lo: Validated[float] = 0.0) -> int: ...

Rules:

* ``predicate(annotation) -> bool`` selects the annotations; ``handler(annotation, ctx) -> str``
  returns the text.
* A handler runs after the built-in ones and only sees what they did not match.
  ``first=True`` puts it ahead of all of them.
* Call ``annotation_to_str(inner, ctx)`` to render nested types, so aliases and imports are
  tracked in ``ctx``.
* The predicate must match the class object stubpy sees. The module you stub is imported
  by stubpy, so import the annotation class from an importable library module, as above.
  The handler list is global to the process.

.. note::

   Handlers only apply to live annotation objects, so they take effect when the module is imported (not with ``--imports none``).

Symbol table access
-------------------

``ast_harvest`` reads a source string and ``build_symbol_table`` turns it into a
:class:`~stubpy.extend.SymbolTable`. Pass ``None`` as the live module to work from source
alone.

.. code-block:: pycon

   >>> from stubpy.extend import ast_harvest, build_symbol_table
   >>> source = """
   ... class Element: ...
   ... class Styled(Element): ...
   ... class Circle(Styled): ...
   ... """
   >>> table = build_symbol_table(None, "shapes", ast_harvest(source))
   >>> table.all_names()
   ['Element', 'Styled', 'Circle']
   >>> table.get_class("Styled").ast_info.bases
   ['Element']

The table offers ``get``, ``get_class``, ``get_function``, ``classes()``, ``functions()``,
``variables()``, ``aliases()``, ``overload_groups()``, ``by_kind(kind)`` and ``sorted_by_line()``.
Its symbols are :class:`~stubpy.extend.ClassSymbol`, :class:`~stubpy.extend.FunctionSymbol`,
:class:`~stubpy.extend.VariableSymbol`, :class:`~stubpy.extend.AliasSymbol` and
:class:`~stubpy.extend.OverloadGroup`.

Forwarding targets
------------------

stubpy follows ``**kwargs`` and ``*args`` into the callable they are passed to by name. When
that callable is chosen at runtime (a plugin, a backend attribute), name it with
:func:`~stubpy.extend.register_forward_resolver`. It is called with the call-site text and the
module's globals and returns the target, or ``None`` to leave it to stubpy:

.. code-block:: python

   # plotting.py
   class Renderer:
       def draw(self, x: float, y: float, *, color: str = "black") -> None: ...


   renderer = Renderer()


   def plot(**kwargs):
       return backend_draw(**kwargs)  # bound by a plugin at run time

.. code-block:: python

   import stubpy
   from stubpy.extend import register_forward_resolver


   @register_forward_resolver
   def backend(name, namespace):
       if name == "backend_draw":
           return namespace["renderer"].draw
       return None


   print(stubpy.render("plotting.py").text)

``plot`` then gets ``draw``'s parameters (a bound method, so without ``self``):

.. code-block:: python

   class Renderer:
       def draw(self, x: float, y: float, *, color: str = "black") -> None: ...

   renderer: Renderer

   def plot(*, x: float, y: float, color: str = "black"): ...

Resolvers need the live module, so ``--imports none`` does not use them.

Stub text hooks
---------------

:func:`~stubpy.extend.register_stub_hook` changes each finished stub before it is written or
compared, for example to add a header:

.. code-block:: python

   import stubpy
   from stubpy.extend import register_stub_hook


   @register_stub_hook
   def header(text, ctx):
       return f"# Stubs for {ctx.module_name}; generated by stubpy.\n" + text


   stubpy.generate("shapes", "stubs")

``stubs/shapes/__init__.pyi`` then starts with ``# Stubs for shapes; generated by stubpy.``

Hooks run in registration order, each on the previous one's result. Register resolvers and hooks
before calling :func:`~stubpy.generate`; the command line does not load them.

Diagnostics and context
-----------------------

:class:`~stubpy.extend.StubContext` carries the :class:`~stubpy.Config`, the diagnostics
collector and the import bookkeeping for one module. Handlers receive it as ``ctx``.
Record issues instead of raising:

.. code-block:: python

   from stubpy.extend import Stage

   ctx.diagnostics.warning(Stage.EMIT, "Validated", "no inner type")

Every public name of the namespace is listed in :doc:`../reference/api/extend`.

See also: :doc:`forwarding`, :doc:`../reference/api/extend`.
