Fill in missing signatures and types
====================================

After this page you can give a stub the signature or return type that introspection cannot
see, leave a symbol or a file out, and have stubpy read missing types from docstrings.

Tutorial lesson: :doc:`../tutorial/02_forwarding/03_when_forwarding_stops/index`.

.. code-block:: python

   from stubpy import hint

   @hint.returns("list[int]")
   def load(path: str):
       return []

.. code-block:: python

   def load(path: str) -> list[int]: ...

Hints
-----
Introspection cannot see everything: JIT-compiled functions, callables built at runtime and
C-implemented functions have no useful signature. The decorators in :mod:`stubpy.hint` tell
stubpy what to write: :func:`~stubpy.hint.signature`, :func:`~stubpy.hint.returns` and
:func:`~stubpy.hint.ignore`.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Decorator
     - Effect on the stub
   * - ``@hint.signature("(x: int) -> str")``
     - Replaces the whole signature. Text is everything after the name, starting with ``(``.
       Methods include ``self`` / ``cls``.
   * - ``@hint.returns("list[int]")``
     - Replaces only the return annotation; the parameters are kept.
   * - ``@hint.ignore``
     - Leaves the function, method or class out of the stub.

Each decorator only sets an attribute on the object and returns it unchanged, so the cost at
runtime is one assignment. stubpy also reads the decorators from the source, so they work with
``--imports none`` and on objects that cannot take attributes. The decorators never appear in the
stub.

A standard ``__signature__`` works too when the module is imported: one set on a method
(``Cls.__init__.__signature__``) replaces that method's signature, and one set on a class that
defines no ``__init__`` of its own (``Circle.__signature__``, with a generic ``__init__`` up the
MRO) gives the class an ``__init__`` with exactly those parameters.


.. code-block:: python

   # hinted.py
   from stubpy import hint

   @hint.signature("(x: float, y: float) -> float")
   def dist(x, y):
       return (x * x + y * y) ** 0.5

   @hint.returns("list[int]")
   def load(path: str):
       return []

   @hint.ignore
   def _debug_dump(): ...

   def plain(a, b=1): ...

``stubpy render hinted.py``:

.. code-block:: python

   def dist(x: float, y: float) -> float: ...
   def load(path: str) -> list[int]: ...
   def plain(a, b: int = 1): ...

``hint.signature`` and ``hint.returns`` raise ``TypeError`` when given a non-string, and
``hint.signature`` raises ``ValueError`` when the text does not start with ``(``.

Keeping stubpy a development dependency
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Your package should not need stubpy at runtime just for the decorators. Fall back to no-ops
when it is not installed:

.. code-block:: python

   try:
       from stubpy import hint
   except ImportError:
       class hint:
           signature = returns = staticmethod(lambda _text: lambda obj: obj)
           ignore = staticmethod(lambda obj: obj)

stubpy finds the decorators by their ``hint.`` prefix in the source, so keep the name
``hint``.

.. note::

   stubpy recognises the ``try: from stubpy import hint`` / ``except ImportError:`` fallback
   pattern and leaves the fallback ``class hint`` out of the stub with or without the import.

Leaving out a whole file
~~~~~~~~~~~~~~~~~~~~~~~~

A ``# stubpy: ignore`` comment in the header of a source file gives that module no stub at all, even
when you name the file directly. The header is everything before the first statement: the leading
comments, the module docstring and the comments right after it.

.. code-block:: python

   """Helpers for the test suite."""
   # stubpy: ignore

Without a stub, type checkers read the source itself. A directive below the first statement has no effect.

Types from docstrings
---------------------

stubpy writes the types the source and the runtime state. Where the source has none, it
fills in only what is certain from the code or what an overridden method declares; types
read from docstrings need
``--infer-types`` (``infer_types = true``) unless they come from a forwarded callee.

.. list-table::
   :header-rows: 1
   :widths: 30 25 45

   * - What
     - When
     - Source of the type
   * - Parameter with a literal default
     - always
     - The literal's type: ``n=3`` becomes ``n: int = 3``. ``None`` stays untyped, and so does
       a compiled callable's parameter unless :ref:`default_inference <config-default_inference>` is ``"all"``.
   * - Keyword forwarded from an unannotated callee
     - always (imported modules)
     - The callee's literal default, else its NumPy, Google or Sphinx docstring
       (for ``__init__``, also the class docstring), when that type is built from builtins
       and ``typing`` names only.
   * - Parameter or return of a method override
     - always (``types_from_base``)
     - The method it overrides, see `Types from the overridden method`_.
   * - Unannotated return
     - always
     - The safe rules below.
   * - The function's own parameters and return
     - ``--infer-types``
     - Its docstring.

.. _hints-inherited-types:

Types from the overridden method
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

An override that leaves out a type takes it from the first method of the same name up the
MRO that has one: its annotation, or its docstring type under ``--infer-types``. A parameter
matches by name and kind (positional-only, keyword-only, ``*args``, ``**kwargs`` and so on),
so a renamed or added parameter keeps the usual rules; the override's own annotation or
docstring type always wins. Inherited types are a best guess for an untyped override (it may
accept more than its base); ``types_from_base = false`` (``--no-types-from-base``) turns them off.

.. code-block:: python

   class Brush:
       def stroke(self, length: float, *, color: Color | None = None) -> Color: ...

   class Pen(Brush):
       def stroke(self, extent, *, color=None):
           ...

.. code-block:: python

   class Pen(Brush):
       def stroke(self, extent, *, color: Color | None = None) -> Color: ...

The type is written as the base's module writes it, with the imports it needs; one that
cannot be imported into the stub is left out. ``__init__`` and ``__new__`` never inherit,
nor does anything from ``object`` or builtin classes. Without importing (``--no-import``),
only bases the run's source files define count. For a generic base, a type variable of the
base is replaced only when the subclass names the base directly with concrete arguments
(``class Seal(Stamp[int])`` turns ``value: T`` into ``value: int``); any other type that uses
a type variable is not inherited.

Safe return types
~~~~~~~~~~~~~~~~~

A function without a return annotation gets one only when every ``return`` agrees on a
type that cannot be wrong:

* no ``return`` with a value: ``-> None`` (stub bodies, generators and functions that end
  in ``raise`` excepted);
* every ``return`` a literal of one type: ``return 1`` / ``return 2`` give ``-> int``;
* ``return self`` and ``return cls(...)`` / ``return type(self)(...)``: ``-> Self`` when
  ``target_python`` is 3.11 or later, else the class name;
* ``return Name(...)`` where ``Name`` is a class of the module: ``-> Name``;
* f-strings and ``str`` methods of a string literal (``", ".join(x)``): ``-> str``;
* builtins whose result type is fixed: ``len`` / ``hash`` → ``int``, ``repr`` / ``str`` →
  ``str``, ``isinstance`` / ``hasattr`` → ``bool``, and so on;
* ``not x`` and ``is`` / ``is not`` / ``in`` / ``not in`` tests: ``-> bool``.

Nothing is inferred when two returns disagree, when the body can fall off the end after a
``return`` value (an implicit ``None``), for ``==`` and ``<`` comparisons (NumPy arrays
return arrays), when a name the rule relies on is rebound in the function, or when the
function has a decorator other than ``staticmethod``, ``classmethod``, ``property``,
``functools.cache`` / ``lru_cache`` / ``cached_property``, ``override`` or ``final``.

These rules apply by default because they read only the code and are exact for it; a
written annotation, a ``@hint.returns`` or a protocol type such as ``__len__ -> int`` always
wins. Docstring types are prose that may be stale, so for the function's own signature they
stay behind ``--infer-types``.

.. code-block:: python

   class Builder:
       def chain(self):
           return self

       def label(self):
           return f"b{self.n}"

       def reset(self):
           self.n = 0

       def pick(self, other):
           return other

.. code-block:: python

   class Builder:
       n: int

       def chain(self) -> Builder: ...   # Self with target_python = "3.11"
       def label(self) -> str: ...
       def reset(self) -> None: ...
       def pick(self, other): ...

Reading docstrings
~~~~~~~~~~~~~~~~~~

``--infer-types`` reads NumPy, Google and Sphinx docstrings, from the source when the module
is not imported (``--imports none``) and from the live object otherwise:

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Docstring
     - Stub
   * - ``x, y : int`` (NumPy)
     - ``x: int, y: int``
   * - ``names : list of str, optional``
     - ``names: list[str] | None = None``
   * - ``mode : {'fast', 'slow'}``
     - ``mode: Literal['fast', 'slow']``
   * - ``tuple of (int, int)`` under ``Returns``
     - ``-> tuple[int, int]``
   * - ``path (str): ...`` and ``**kwargs (Any): ...`` under ``Args:`` (Google)
     - ``path: str``, ``**kwargs: Any``
   * - ``int: ...`` under ``Yields:`` / ``Yields``
     - ``-> Iterator[int]``
   * - ``:type path: str`` and ``:rtype: bytes`` (Sphinx)
     - ``path: str``, ``-> bytes``

A type made only of builtins and ``typing`` names becomes an annotation. Any other type
(``array_like``, ``pathlib.Path``) is kept as a ``# type:`` comment on the parameter, and a
return type is dropped. ``--verbose`` lists, per function, how many types were filled and
which were kept as comments.

Aliases from private modules
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A type alias defined in a private module (one with a ``_``-prefixed part, such as
``pkg._types``) is written as its value when the module does not list it in ``__all__``:
users of the stub cannot import it by name.

.. stub-example::
   :name: pkg/api.py
   :imports:
   :show: get

   # pkg/_types.py
   VerifyType = bool | str

   # pkg/api.py
   from . import _types as _t

   def get(url: str, verify: _t.VerifyType = True) -> None: ...

Aliases from public modules, and aliases a private module exports through ``__all__``
(a shared ``_typing`` module, say), keep their names and are imported. ``NewType`` and
``type`` statements always keep their names. The rewrite needs the module to be imported;
with ``--no-import`` the annotation is copied as written.

See also: :doc:`compiled`, :ref:`infer_types <config-infer_types>`, :doc:`../reference/api/hint`.
