``*args`` and ``**kwargs`` expansion
====================================

After this page you know which forwarding calls stubpy follows, what the stub looks like for
each, how the descriptions of the expanded parameters reach the docstring, and how to turn the
expansion off.

When a function takes ``*args`` or ``**kwargs`` and passes them on, the caller can supply
whatever the callee accepts. stubpy finds the callee and writes those parameters into the
stub, so editors and type checkers see them. Parameters reached through ``**kwargs`` are
keyword-only and come after the function's own; parameters reached through ``*args`` are
positional-only (see :ref:`forwarding-args`).

Every output below was produced by ``stubpy render <file>``; ``--no-import`` gives the same
result. What the body does with the arguments before passing them on (``pop``, reading a key,
branching on a literal, copying an object with changes) is in
:doc:`../explanation/forwarding-advanced`.

Through the MRO: ``super().__init__(**kwargs)``
-----------------------------------------------

.. code-block:: python

   # mro.py
   class Element:
       def __init__(self, id: str = "", hidden: bool = False): ...


   class Styled(Element):
       def __init__(self, fill: str = "none", *, stroke: str = "black", **kwargs):
           super().__init__(**kwargs)


   class Circle(Styled):
       def __init__(self, r: float, **kwargs):
           super().__init__(**kwargs)

.. code-block:: python

   class Element:
       def __init__(self, id: str = "", hidden: bool = False) -> None: ...

   class Styled(Element):
       def __init__(
           self,
           fill: str = "none",
           *,
           stroke: str = "black",
           id: str = "",
           hidden: bool = False,
       ) -> None: ...

   class Circle(Styled):
       def __init__(
           self,
           r: float,
           *,
           fill: str = "none",
           stroke: str = "black",
           id: str = "",
           hidden: bool = False,
       ) -> None: ...

``Circle`` collects the parameters of every class on the way up. Names the child already
declares are not repeated.

``cls(**kwargs)`` in a class method
-----------------------------------

A class method that forwards into ``cls(...)`` is resolved against ``cls.__init__``.

.. code-block:: python

   # clsfwd.py
   class Base:
       def __init__(self, a: int, b: str = "x"): ...


   class Widget(Base):
       @classmethod
       def create(cls, name: str, **kwargs) -> "Widget":
           return cls(**kwargs)

.. code-block:: python

   class Widget(Base):
       @classmethod
       def create(cls, name: str, *, a: int, b: str = "x") -> Widget: ...

``self.method(**kwargs)``
-------------------------

.. code-block:: python

   class Panel:
       def __init__(self, title: str, border: int = 1): ...

       def configure(self, *, wrap: bool = False, indent: int = 0) -> None: ...

       def update(self, title: str, **kwargs) -> None:
           self.configure(**kwargs)

.. code-block:: python

   class Panel:
       def __init__(self, title: str, border: int = 1) -> None: ...
       def configure(self, *, wrap: bool = False, indent: int = 0) -> None: ...
       def update(self, title: str, *, wrap: bool = False, indent: int = 0) -> None: ...

Plain function forwarding
-------------------------

Module-level functions are resolved too, including chains of them.

.. code-block:: python

   # funcs.py
   def connect(host: str, port: int = 80, *, timeout: float = 5.0, ssl: bool = False) -> None: ...


   def fetch(url: str, **kwargs) -> bytes:
       connect("localhost", **kwargs)
       return b""

.. code-block:: python

   def fetch(url: str, *, port: int = 80, timeout: float = 5.0, ssl: bool = False) -> bytes: ...

``host`` is missing because the call binds it (``"localhost"``).

Pre-bound arguments with ``*args, **kwargs``
--------------------------------------------

Arguments the call binds are removed from the result. When ``*args`` is forwarded together
with ``**kwargs``, the remaining positional parameters take its place.

.. code-block:: python

   def prebound(*args, **kwargs):
       connect("example.org", *args, **kwargs)

.. code-block:: python

   def prebound(port: int = 80, *, timeout: float = 5.0, ssl: bool = False) -> None: ...

``host`` is bound by the call, so ``*args`` becomes ``port``.

.. code-block:: python

   def draw(x: int, y: int, *, color: str = "red") -> None: ...

   def draw_all(*args, **kwargs) -> None:
       draw(*args, **kwargs)

.. code-block:: python

   def draw_all(x: int, y: int, *, color: str = "red") -> None: ...

Positional-only parameters of a callee that end up behind ``**kwargs`` are promoted to
positional-or-keyword, so the stub stays valid. An explicitly annotated ``*args``
(``*elements: Element``) is kept.

.. _forwarding-args:

Forwarding ``*args``
--------------------

Alone, ``*args`` is expanded into positional-only parameters, because the caller can only
pass them by position. Keyword-only parameters of the callee are not offered, and a typed
``*rest`` in the callee types the caller's ``*args``.

.. code-block:: python

   # pos.py
   def target(a: int, b: str = "x", /, c: float = 1.0, *rest: bytes, k: bool = False) -> None: ...

   def f(*args):
       target(*args)

   def g(x: str, *args):
       target(x, *args)

.. code-block:: python

   def f(a: int, b: str = "x", c: float = 1.0, /, *args: bytes) -> None: ...
   def g(x: str, b: str = "x", c: float = 1.0, /, *args: bytes) -> None: ...

``k`` is dropped. In ``g`` the call binds ``a`` to ``x``, so ``*args`` starts at ``b``; the
caller's own ``x`` comes before positional-only parameters and becomes positional-only too.

Unpacking is followed like ``f(*args)``. A slice that drops the first arguments
(``*args[1:]``) adds one ``args_i`` parameter per dropped argument; a slice with an end stays
``*args``:

.. code-block:: python

   # unpack.py
   def target(a: int, b: str = "x", /) -> None: ...

   def f(*args):
       first, *rest = args
       target(first, *rest)

   def h(*args):
       target(*args[1:])

.. code-block:: python

   def f(a: int, b: str = "x", /) -> None: ...
   def h(args_0: Any, a: int, b: str = "x", /) -> None: ...

The same call shapes work as for ``**kwargs``: ``super().__init__(*args)``, ``cls(*args)``
in a class method, ``self.method(*args)``, plain functions and ``functools.partial``
variables.

Callees with a text signature resolve too: ``math.atan2(*args)`` gives
``def f(y, x, /)``. An ``@overload``-ed callee gives one ``@overload`` per variant,
each with positional-only parameters:

.. code-block:: python

   @overload
   def ov(a: int, /) -> int: ...
   @overload
   def ov(a: str, b: str, /) -> str: ...
   def ov(*a): ...

   def wrapped(*args):
       return ov(*args)

.. code-block:: python

   @overload
   def wrapped(a: int, /) -> int: ...
   @overload
   def wrapped(a: str, b: str, /) -> str: ...

``*args`` and ``**kwargs`` can go to different callees; the results combine:

.. code-block:: python

   def pos_only(a: int, b: int, /): ...
   def kw_only(*, k: int): ...

   def both(*args, **kwargs):
       pos_only(*args)
       kw_only(**kwargs)

.. code-block:: python

   def both(a: int, b: int, /, *, k: int) -> None: ...

Other callees and call shapes
-----------------------------

* Attribute callees: ``net.connect(**kw)`` after ``from . import net``, ``pkg.sub.f(**kw)``
  after ``import pkg.sub``, at module level or imported inside the function.
* A ``functools.partial`` stored in a variable (``quick = partial(connect, port=8080)``):
  the bound arguments are applied as ``inspect.signature`` does.
* Merged dictionaries: ``inner(**{**defaults, **kwargs, "c": 5})`` forwards ``**kwargs``; keys
  written after ``**kwargs`` (``c``) are fixed by the call and left out.
* A ``functools.wraps`` decorator gives the decorated function the signature of the wrapped
  one.
* Dataclass, ``attrs``, ``NamedTuple`` and ``TypedDict`` constructors: ``Point(**kw)`` expands
  to the fields; ``TypedDict`` keys become keyword-only, optional keys default to ``...``.
  An ``attrs`` class (``@attr.s``, ``@attrs.define``, ``@attr.dataclass``, ...) also gets its
  synthesised ``__init__`` written in its stub: types come from the annotation, ``type=``, a
  literal ``default`` or a builtin ``factory``, ``kw_only`` and ``init=False`` are respected,
  a leading underscore is dropped from the parameter name (or ``alias=`` used), and a
  converter function's annotated input type types the parameter.
* ``**kwargs: Unpack[Options]`` is kept as written in the function's own stub; a caller
  forwarding into it gets the keys of ``Options``. This holds alike for module functions
  and methods (``self.request(**kwargs)``), and when ``Options`` lives in another module or
  is imported under ``if TYPE_CHECKING:``. A function that is itself typed
  ``Unpack[Options]`` but forwards into such a callee gets the callee's keys.
* A function or method whose parameters are exactly ``*args, **kwargs``, passed on unchanged
  to an ``@overload``-ed callee, gets one ``@overload`` per callee variant.
* A decorator typed with ``ParamSpec`` (``(*args: P.args, **kwargs: P.kwargs)`` closing over
  the wrapped function) keeps the wrapped function's signature, even without
  ``functools.wraps``.

.. dropdown:: What is not resolved


   When stubpy cannot find the callee, or the call builds the arguments some other way, the
   signature is left as written:

   .. code-block:: python

      def untouched(x, **kwargs): ...          # nothing forwarded: unchanged

      def g(a, **kwargs):
          inner(a, **{k: v for k, v in kwargs.items()})   # computed dictionary: unchanged, WARNING

.. _forwarded-docs:

Descriptions of forwarded parameters
------------------------------------

An expanded parameter also brings its description from the docstring that documents it, so
an editor's hover shows it on the caller. The entry is added to the parameter section of the
function's own docstring, in that docstring's style: NumPy (``Parameters``), Google (``Args:``)
or Sphinx (``:param name:`` / ``:type name:``). The source may use another style; it is read
into a neutral form and written in the target's.

.. code-block:: python

   # paint.py
   class Brush:
       def __init__(self, color: str = "black", width: float = 1.0):
           """A brush.

           Parameters
           ----------
           color : str
               Paint colour.
           width : int
               Stroke width in pixels.
           """

   class Crayon(Brush):
       def __init__(self, wax: str = "soft", **kwargs):
           """A wax crayon.

           Args:
               wax (str): Wax hardness.
           """
           super().__init__(**kwargs)

``stubpy render paint.py`` (``Brush`` unchanged):

.. code-block:: python

   class Crayon(Brush):
       def __init__(
           self,
           wax: str = "soft",
           *,
           color: str = "black",
           width: float = 1.0,
       ) -> None:
           """A wax crayon.

           Args:
               wax (str): Wax hardness.
               color (str): Paint colour.
               width: Stroke width in pixels.
           """

The rules:

* Only parameters the function does not document itself are added, in signature order, before
  an existing ``*args`` / ``**kwargs`` entry, which is kept.
* Each entry comes from the nearest docstring that documents it: a ``super()`` chain looks at
  every ancestor method on the way before the one that defines the parameter, and an
  ``__init__`` also at its class docstring.
* The documented type is kept only when it says what the stub's annotation says (``width : int``
  above is not ``float``, so only the description is written).
* An expanded parameter the callee leaves unannotated takes its type from that same docstring,
  when the type is made of builtins and ``typing`` names (``label : str`` gives
  ``label: str | None = None``). A ``super()`` chain takes it from the nearest ancestor that
  documents the parameter, as for the description.
* A function without a docstring, or without sections, gets a new section in the style of the
  source docstring.
* A docstring that mixes styles, uses Epydoc, or whose parameter section stubpy cannot read
  cleanly is left exactly as written.
* Above :ref:`forward_docs_limit <config-forward_docs_limit>` entries (15), none are added;
  a See Also entry (``.. seealso::`` in Sphinx) names the source instead.

The docstring is written whether or not :ref:`include_docstrings <config-include_docstrings>` is
on, since the stub's docstring is what an editor shows. ``stubpy docstrings`` keeps these entries
and does not report them as out of date (see :doc:`compiled`). The same result comes with
``--no-import``.

Turn the expansion off
----------------------

``forward_kwargs = false`` (``--no-forward-kwargs``) keeps ``**kwargs`` as written;
``forward_args = false`` (``--no-forward-args``) does the same for ``*args``. The two are
independent. ``forward_docs = false`` (``--no-forward-docs``) keeps the expansion and
leaves the docstrings as written.

.. code-block:: python

   # multi.py
   class Base:
       def __init__(self, a: int, b: int = 0): ...

   class Child(Base):
       def __init__(self, c: str, **kwargs):
           super().__init__(**kwargs)

``stubpy render multi.py --no-forward-kwargs``:

.. code-block:: python

   class Base:
       def __init__(self, a: int, b: int = 0) -> None: ...

   class Child(Base):
       def __init__(self, c: str, **kwargs) -> None: ...

.. dropdown:: How it works


   When the module is imported, stubpy combines the live classes (for the MRO and the real
   signatures) with an AST pass over the source (for the forwarding calls, ``pop`` and
   ``del``).

   With ``--imports none`` (``--no-import``), or when the import fails or is blocked by the
   import policy, nothing is imported. One run keeps an index of the harvested sources; names
   are followed through imports (relative, absolute within the package, and imports inside the
   function), module attributes, aliases and ``partial`` variables; class MROs are linearised
   from the source bases. The same call-site rules apply (positional pre-binding, ``pop`` /
   ``del``, ``cls(...)``, ``type(self)(...)``, ``self.m(...)``, ``super()`` and
   ``Base.m(self, ...)``), so the result matches the live result wherever the source says enough.
   Annotations and defaults written in another module are imported into the stub
   (``from .base import Color``) or dropped when they cannot be.

   A base class or callee outside the package is read from the source of the installed
   package (or its bundled ``.pyi`` or ``<name>-stubs`` package), located without importing it.
   Standard-library and builtin callees (``open``, ``subprocess.run``, ``json.dumps``,
   ``logging.Logger.log`` reached through a typed attribute) resolve in both modes, since
   importing the standard library is always allowed. A base that cannot be found stops the
   walk. See :doc:`../explanation/source-and-runtime` and :doc:`../explanation/architecture`.


See also: :doc:`../explanation/forwarding-advanced`, :doc:`extending` (forwarding targets chosen at
runtime), :ref:`forward_kwargs <config-forward_kwargs>`, :ref:`forward_docs <config-forward_docs>`.
