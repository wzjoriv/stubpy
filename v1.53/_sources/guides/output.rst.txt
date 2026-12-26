Output style
============

After this page you can choose how unions and aliases are spelled, how long a line may be, and
whether version branches are kept. These options change how the stub is written, not what it
contains; each is a :doc:`config key <../reference/config>` and a flag.

Style options
-------------

``union_style`` and ``alias_style`` change how unions and alias declarations are written, with
or without the import. ``stubpy render aliases.py`` writes the defaults:

.. stub-example::
   :name: aliases.py

   from typing import TypeAlias, Optional, Union

   Length: TypeAlias = str | float | int

   class Box:
       def __init__(self, w: Length, h: Optional[Length] = None, tag: Union[str, None] = None): ...

and ``stubpy render aliases.py --union-style legacy --alias-style pep695``:

.. stub-example::
   :name: aliases.py
   :hide-source:
   :config: {"union_style": "legacy", "alias_style": "pep695"}

   from typing import TypeAlias, Optional, Union

   Length: TypeAlias = str | float | int

   class Box:
       def __init__(self, w: Length, h: Optional[Length] = None, tag: Union[str, None] = None): ...

.. note::

   Annotations that name an alias (``Length``, ``types.Length``) keep the alias name with or
   without the import; the style applies to the alias declaration itself. See
   :doc:`../explanation/source-and-runtime`.

Deprecated ``typing`` aliases are always written in their modern form: ``List[int]`` becomes
``list[int]`` (likewise ``Dict``, ``Set``, ``FrozenSet``, ``Tuple``, ``Type``),
``ContextManager[str]`` becomes ``AbstractContextManager[str]`` from ``contextlib``, and
``Callable``, ``Iterator``, ``Mapping``, ``Sequence`` and the other abstract collections are
imported from ``collections.abc`` (``Pattern`` and ``Match`` from ``re``). Names a module
defines itself or imports from another package are left alone.

Line length
-----------

A signature stays on one line when it fits in :ref:`line_length <config-line_length>` columns (default 88, or ruff's
``line-length`` when stubpy has no setting of its own) and is split one parameter per line when it
does not:

.. code-block:: python

   def area(width: float, height: float, scale: float = 1.0) -> float: ...

   def render(
       canvas: Canvas,
       shapes: Sequence[Shape],
       *,
       background: Color | None = None,
       antialias: bool = True,
   ) -> Image: ...

The width is a target, not a guarantee: a single parameter longer than the width stays whole, and
a line is only rewritten when the result still parses. A signature with a comment on one of its
parameters keeps its layout.

Stubs come out in ruff's ``.pyi`` format, the layout typeshed uses, so ``ruff format`` leaves them
unchanged: double-quoted strings, an empty class on one line (``class Error(Exception): ...``), no blank
line between consecutive functions or methods, one blank line around top-level classes, and long lines
split at the line length (a long union wrapped in parentheses with one member per line, long lists and
base classes one item per line).

stubpy keeps the source's order of definitions and writes imports sorted (standard library,
third-party, then relative). For a house style beyond that, run ruff on the stubs; it formats and
checks ``.pyi`` files, including its ``PYI`` stub rules:

.. code-block:: console

   $ stubpy src/mypkg -o stubs
   $ ruff format stubs && ruff check --fix stubs

Version and platform branches
-----------------------------

Module-level and class-level ``if`` statements whose tests only compare ``sys.version_info``
(``>=``, ``<``, slices such as ``sys.version_info[:2]``) or ``sys.platform`` (``==``, ``!=``,
``startswith``), combined with ``and``, ``or`` and ``not``, are copied into the stub with
their ``elif`` and ``else`` branches, as typeshed writes them. Each branch holds the stubs of
the names it defines, and the imports it needs.

.. stub-example::
   :name: compat.py

   import sys

   if sys.version_info >= (3, 11):
       from typing import Self
   else:
       from typing_extensions import Self

   if sys.platform == "win32":
       DEFAULT_SHELL = "cmd.exe"
   else:
       DEFAULT_SHELL = "/bin/sh"


   class Path:
       def joined(self, part: str) -> Self: ...

       if sys.version_info >= (3, 12):
           def walk(self) -> list[Self]: ...

A module-level ``assert`` of such a test tells type checkers that the rest of the module exists only
where the test holds, whether written plainly or as ``assert not TYPE_CHECKING or <test>``, so the
check never runs. The stub puts everything after it under ``if <test>:``; what comes before stays on
every platform:

.. stub-example::
   :name: _epoll_backend.py

   import sys
   from typing import TYPE_CHECKING


   class Waiters:
       count: int = 0


   assert not TYPE_CHECKING or sys.platform == "linux"


   class EpollPoller:
       def poll(self, timeout: float) -> list[int]: ...

The imported module only holds the branch the running interpreter took: that
branch is introspected as usual, the others are stubbed from the source. PEP 695 syntax inside
a branch (``def f[T]``, ``class C[T]``, ``type X[T] = ...``) is rewritten with ``TypeVar``,
``Generic`` and ``TypeAlias`` so the stub still parses on Python 3.10. ``if TYPE_CHECKING:``
and other tests (``if HAS_NUMPY:``) are unchanged: the ``TYPE_CHECKING`` side is stubbed, and
both sides of an unknown test are merged.

``--version-branches resolve`` (``version_branches = "resolve"``) keeps only the branch the
running interpreter takes (``Self`` comes from ``typing_extensions`` because the default
:ref:`target_python <config-target_python>` is 3.10):

.. stub-example::
   :name: compat.py
   :hide-source:
   :config: {"version_branches": "resolve"}

   import sys

   if sys.version_info >= (3, 11):
       from typing import Self
   else:
       from typing_extensions import Self

   if sys.platform == "win32":
       DEFAULT_SHELL = "cmd.exe"
   else:
       DEFAULT_SHELL = "/bin/sh"


   class Path:
       def joined(self, part: str) -> Self: ...

       if sys.version_info >= (3, 12):
           def walk(self) -> list[Self]: ...

See also: :doc:`../reference/config`, :doc:`../explanation/source-and-runtime`.
