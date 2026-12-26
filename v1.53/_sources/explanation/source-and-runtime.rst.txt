Source and runtime
==================

stubpy has one pipeline. It always parses the source. Unless the import policy forbids it (see
:doc:`../guides/imports`), it also imports the module and uses the live objects wherever they
say more than the source does. The two are merged per symbol and per parameter, so a module is
never stubbed from one side alone when the other has the better answer.

What comes from where
---------------------

.. list-table::
   :header-rows: 1
   :widths: 34 33 33

   * - Aspect
     - Live module
     - Source
   * - Evaluated signatures and types
     - Used.
     - Fallback when the import fails.
   * - Inherited members, third-party bases
     - Resolved from the real classes.
     - Followed through imports inside the package, and into installed packages by reading
       their source (or bundled ``.pyi`` / ``<name>-stubs``) without importing them.
       Standard-library and builtin callees resolve in both modes.
   * - Compiled extension modules
     - The only source (see :doc:`../guides/compiled`).
     - Not available.
   * - ``**kwargs`` / ``*args`` forwarding
     - Traced through the live callees and MRO.
     - Traced through the harvested sources; closes a ``**kwargs`` that runtime leaves open
       when it can (see :doc:`../guides/forwarding`).
   * - Aliases (``LengthLike``)
     - Expanded to the union.
     - Kept as written, also for class attributes.
   * - Defaults that read a module attribute (``os.sep``, ``math.pi``)
     - The evaluated, platform-specific value.
     - Kept as written; the import is added.
   * - Decorators, ``sys.version_info`` / ``sys.platform`` branches
     - Only what the running interpreter took.
     - All branches and the decorators.
   * - Raw annotations, ``TYPE_CHECKING`` names
     - Resolved, or lost when the name is not importable at runtime.
     - Kept; also imported into a subclass stub in another module that inherits a parameter
       typed with one.
   * - Callables wrapped without ``functools.wraps``
     - Seen as ``(*args, **kwargs)``.
     - The real ``def`` signature is taken.

.. _protocol-dunders:

Protocol dunders
~~~~~~~~~~~~~~~~

With or without the import, a dunder method with a fixed protocol signature gets the types its source
leaves out; a written annotation is never replaced.

.. list-table::
   :header-rows: 1
   :widths: 55 45

   * - Methods
     - Filled in
   * - ``__eq__``, ``__ne__``
     - ``other: object``, ``-> bool``
   * - ``__lt__``, ``__le__``, ``__gt__``, ``__ge__``, ``__bool__``, ``__contains__``
     - ``-> bool``
   * - ``__hash__``, ``__len__``, ``__int__``, ``__index__``
     - ``-> int``
   * - ``__repr__``, ``__str__``; ``__format__``
     - ``-> str``; ``__format__`` also ``format_spec: str``
   * - ``__bytes__``, ``__float__``, ``__complex__``
     - ``-> bytes``, ``-> float``, ``-> complex``
   * - ``__init__``, ``__init_subclass__``, ``__setattr__``, ``__delattr__``,
       ``__setitem__``, ``__delitem__``
     - ``-> None``

``__iter__`` and other dunders whose types depend on the class are left as written.

How they are merged
-------------------

The source wins wherever the live module is missing or worse. Aliases and defaults keep
their written form:

.. code-block:: python

   # mixed.py
   import math, os
   from typing import TypeAlias

   LengthLike: TypeAlias = str | float | int

   def f(x: LengthLike, y=os.sep, z=math.pi): ...

``stubpy render mixed.py`` gives the same stub on every platform:

.. code-block:: python

   import math
   import os
   from typing import TypeAlias

   LengthLike: TypeAlias = str | float | int

   def f(x: LengthLike, y: str = os.sep, z: float = math.pi): ...

Runtime alone would have written ``x: str | float | int`` and ``y: str = "\\"`` on Windows.

A decorator without ``functools.wraps`` hides the signature from introspection:

.. code-block:: python

   # deco.py
   def logged(fn):
       def inner(*args, **kwargs):
           return fn(*args, **kwargs)
       return inner

   @logged
   def area(w: int, h: int = 1) -> int: ...

Runtime sees ``inner(*args, **kwargs)``. stubpy takes the ``def``:

.. code-block:: python

   def area(w: int, h: int = 1) -> int: ...

Annotations under ``TYPE_CHECKING`` are kept even though they do not exist at runtime:

.. code-block:: python

   # pk/base.py
   from typing import TYPE_CHECKING
   if TYPE_CHECKING:
       from .shapes import Shape

   class Base:
       def __init__(self, shape: "Shape"): ...

   # pk/box.py
   from .base import Base

   class Box(Base):
       def __init__(self, *args, **kwargs):
           super().__init__(*args, **kwargs)

``stubpy render pk/box.py`` imports ``Shape`` into the ``Box`` stub and keeps
``shape: Shape`` in its signature.

Names and visibility
--------------------

These apply with or without the import:

* A module that defines ``__all__`` is stubbed with only the names it lists
  (``respect_all``, on by default).
* Names that start with ``_`` are left out unless ``include_private`` is on. Dunders and the
  notebook display methods (``_repr_html_``, ``_repr_svg_``, ``_ipython_display_`` and the rest of
  IPython's display protocol) are public API and always kept.
* A private name the package's own code reaches from another module stays, since a type checker
  that reads one module of the package takes the others from their stubs: a module-level name a
  sibling imports, and a class member another module reads, such as ``self._register()`` in a
  subclass or ``RENDERERS._register()`` on an instance. A member is kept on the class that defines
  it, and only when the source shows the receiver's class; ``keep_used_private = false`` drops
  members.
* A ``# stubpy: ignore`` comment in a file's header (before the first statement, docstring included) gives
  it no stub at all; see :doc:`../guides/hints`.
* ``@hint.ignore`` leaves one function or class out; see :doc:`../guides/hints`.

.. code-block:: python

   # priv.py
   __all__ = ["a"]
   def a(): ...
   def b(): ...
   def _c(): ...

``stubpy render priv.py`` gives only ``a``. ``--no-respect-all`` adds ``b``;
``--include-private`` adds ``_c``.

Two rules decide what an untyped public name becomes:

* A variable whose type nothing states (``HOME = os.environ.get("HOME", "")`` stubbed from source)
  is declared ``HOME: Incomplete`` rather than left out, so code that uses it still type-checks.
* With the import, names the run time binds that the source never assigns (``globals()["green"] =
  make("green")``) are stubbed too, and a name bound to a function made in the module
  (``red = make("red")``, a closure) becomes a ``def`` with that function's signature.

.. _overridden-final:

Overridden ``Final`` attributes
-------------------------------

A class attribute marked ``Final`` cannot be overridden, yet some packages do override one in a
subclass, or use ``Final`` on an attribute a base declares writable. Python does not enforce it, but a
type checker rejects the copied stub. stubpy declares such an attribute with its plain type instead and
reports a warning for each one, with or without the import:

.. code-block:: python

   from typing import Final

   class Node:
       tagname: str

   class Element(Node):
       tagname: Final = "element"           # overrides the writable Node.tagname
       valid: Final = ("ids", "classes")    # overridden below

   class Paragraph(Element):
       valid: Final = Element.valid + ("align",)

becomes ``tagname: str`` in ``Element`` and ``valid: tuple[str, ...]`` in both classes. The type is
the one ``Final[T]`` gives, else the annotation another class of the module writes, else the type of
the value, widened (``str``, not ``Literal["element"]``) so every override fits; it is a ``ClassVar``
when the other declaration is one. Every subclass in the package counts, in any module, and so does a
second base that binds the same name. :ref:`overridden_final = "keep" <config-overridden_final>` keeps
the author's ``Final``.

Lazy module attributes
----------------------

A module ``__getattr__`` (PEP 562) that loads names on first use is read from the source: a
mapping such as ``{"Canvas": ".core"}`` or ``{"parse": ("io.parser", "parse")}`` tested with
``if name in MAPPING:``, and ``if name == "Canvas":`` branches that import the name and
return it. When the module is imported, the remaining ``__all__`` names are looked up with
``getattr(module, name)``. Each lazy name becomes a re-export (``from .core import Canvas as
Canvas``) or, for a plain value, a typed variable.

.. stub-example::
   :name: pkg/__init__.py

   import importlib

   __all__ = ["Canvas", "VERSION"]
   _LAZY = {"Canvas": ".core"}

   def __getattr__(name):
       if name in _LAZY:
           return getattr(importlib.import_module(_LAZY[name], __name__), name)
       if name == "VERSION":
           return "1.0"
       raise AttributeError(name)

``__getattr__`` itself leaves the stub when it ends by raising and every lazy name was
found. Otherwise it stays, with an INFO diagnostic naming the unresolved names.

See also: :doc:`../guides/imports`, :doc:`architecture`.
