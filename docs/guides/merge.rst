Merge with existing stubs
=========================

A generated stub is often a starting point: you narrow a type, add an overload the source
cannot express, or document a class by hand. Marker comments tell stubpy which parts are
yours, so regenerating never throws that work away. There are two kinds of markers:

* **Manual blocks**, between ``# stubpy: manual begin`` and ``# stubpy: manual end``, hold
  what you wrote. The rest of the stub is regenerated and each block is put back where it was.
  Use them when most of the stub is generated and you own a few definitions.
* **Generated regions**, between ``# stubpy: generated begin`` and ``# stubpy: generated end``,
  hold what stubpy writes. Only the regions are refreshed; every byte outside them stays as
  you wrote it. Use them when most of the stub is yours and stubpy fills in a few parts.

By default (``merge = "auto"``) a stub with either kind of marker is merged into and any
other stub is overwritten as usual, so adding a marker is all it takes to opt in.

Manual blocks
-------------

Start from a generated stub and wrap your own definitions in manual blocks:

.. code-block:: python

   # stubs/mypkg/client.pyi
   # stubpy: manual begin
   from typing import Final

   VERSION: Final = "2.0"
   # stubpy: manual end

   class Client:
       def __init__(self, host: str, port: int = 80) -> None: ...
       # stubpy: manual begin
       def get(self, path: str) -> bytes | None: ...   # narrower than the source says
       # stubpy: manual end

   def connect(host: str) -> Client: ...

Later the source gains ``Client.close`` and ``disconnect``, and ``connect`` takes a
``timeout``. Run stubpy as usual (``--dry-run --diff`` previews the change):

.. code-block:: console

   $ stubpy src/mypkg -o stubs

.. code-block:: python

   # stubpy: manual begin
   from typing import Final

   VERSION: Final = "2.0"
   # stubpy: manual end

   class Client:
       def __init__(self, host: str, port: int = 80) -> None: ...
       # stubpy: manual begin
       def get(self, path: str) -> bytes | None: ...   # narrower than the source says
       # stubpy: manual end
       def close(self) -> None: ...

   def connect(host: str, timeout: float = 10.0) -> Client: ...

   def disconnect(client: Client) -> None: ...

The rules:

* **Your definition wins.** A function, class or variable defined in a manual block replaces
  every generated definition of that name in the same scope, overloads included, so there are
  never duplicates; above, the generated ``VERSION: str`` and ``get`` are left out, with an
  INFO note (``--verbose``). The block takes the place of the definition it replaces.
  Generated imports are always kept, and a block may import what it needs.
* **Blocks keep their scope.** A block at module level stays at module level; a block in
  ``class C:`` goes back into the regenerated ``C`` (nested classes by their full name), at the
  generated stub's indentation.
* **Blocks keep their place.** A block that replaces nothing follows the generated definition
  it followed before. A block that opened its scope stays first (after a docstring and
  ``from __future__`` imports). If the definition it followed is gone, the block moves to the
  end of its scope.
* **Nothing you wrote is lost.** If a block's class is no longer generated, the block is kept
  at the end of the module, with a WARNING so you can move or delete it.
* A block replaces whole statements only: if one generated statement binds several names
  (``a = b = 0``, or a version branch) and a block defines only some of them, the merge is an
  ERROR asking you to move all of them into the block.

Generated regions
-----------------

With ``merge = "always"`` (``--merge always``) the first run, with no stub on disk, writes the
whole stub as one generated region:

.. code-block:: python

   # stubpy: generated begin
   VERSION: str

   class Client:
       def __init__(self, host: str, port: int = 80) -> None: ...
       def get(self, path: str) -> bytes: ...

   def connect(host: str) -> Client: ...
   # stubpy: generated end

Now take it over: move what you want to own out of the region, and put regions where
generated code should go, also inside a class:

.. code-block:: python

   # Reviewed by hand; regenerate with: stubpy src/mypkg -o stubs
   from typing import Final

   VERSION: Final = "2.0"

   # stubpy: generated begin
   def connect(host: str) -> Client: ...
   # stubpy: generated end

   class Client:
       """A client you configure by hand."""
       def get(self, path: str) -> bytes | None: ...   # narrower than the source says
       # stubpy: generated begin
       def __init__(self, host: str, port: int = 80) -> None: ...
       # stubpy: generated end

After the same source change, the next run refreshes only the regions:

.. code-block:: python

   # Reviewed by hand; regenerate with: stubpy src/mypkg -o stubs
   from typing import Final

   VERSION: Final = "2.0"

   # stubpy: generated begin
   def connect(host: str, timeout: float = 10.0) -> Client: ...

   def disconnect(client: Client) -> None: ...
   # stubpy: generated end

   class Client:
       """A client you configure by hand."""
       def get(self, path: str) -> bytes | None: ...   # narrower than the source says
       # stubpy: generated begin
       def __init__(self, host: str, port: int = 80) -> None: ...
       def close(self) -> None: ...
       # stubpy: generated end

How regions are filled:

* A region at module level receives the module's generated statements; a region indented in
  ``class C:`` receives the generated members of ``C`` (nested classes work the same way).
* Several regions in one scope share its statements. A definition stays in the region that
  held it on the last run; a new one joins the region of the definition before it; imports go
  to the first region. Removed or renamed definitions disappear from their region.
* A name defined in the same scope outside the regions wins: the generated definition is left
  out with an INFO note. This is how ``VERSION``, ``Client`` and ``Client.get`` stay yours.
* A class region that would end up empty gets ``...`` so the class still parses.

A stub with generated regions may also contain manual blocks. They sit outside the regions, so
they are kept exactly as written, and their definitions win like any other text outside the
regions. A manual block cannot sit inside a generated region.

Markers
-------

* Generated regions open with ``# stubpy: generated begin``; ``gen`` and ``auto-generated``
  (or ``auto generated``, ``autogenerated``) are other spellings of ``generated``, read
  forever. stubpy writes ``generated``, and rewrites an ``auto-generated`` marker (the
  spelling it wrote before 1.28.0) to it on the next merge, so ``check`` reports such a stub
  as stale once. Manual
  blocks open with ``# stubpy: manual begin``. A bare ``# stubpy: begin`` is an ERROR because
  it does not say which kind it opens.
* Either kind closes with its own end marker or with a bare ``# stubpy: end``. An end marker
  of the other kind, or one with no block open, is an ERROR.
* Blocks never nest, so a begin marker also closes the block that is open. A block still open
  at the end of the file ends there, with a WARNING; in a stub without generated regions the
  manual block gets its end marker back on the next write.
* Markers are matched without regard to case or spacing (``#STUBPY:MANUAL BEGIN``,
  ``#  stubpy  end``), with or without the colon, with a trailing ``\r`` or a leading BOM.
* An end marker must be indented like its begin marker, and every line between them at least
  as much; anything else is an ERROR naming the line.

Choosing when to merge
----------------------

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - ``merge``
     - Behavior
   * - ``"auto"`` (default)
     - Merge into an existing stub that has markers of either kind; write any other stub as
       usual (a new stub gets no markers).
   * - ``"always"`` (``--merge always``)
     - Always merge. A new stub is written as one generated region; an existing stub without
       markers is treated as hand-written and left unchanged, with a WARNING.
   * - ``"never"`` (``--merge never``)
     - Never merge: overwrite existing stubs, markers and all.

``stubpy check`` merges the same way before it compares, so your blocks and hand edits never
count as stale; only a change to the generated part does.

Safety
------

* Stubs are written atomically (a temporary file, then a rename), so an interrupted run never
  leaves a half-written stub.
* A merged result that would not parse is never written. A marker error, a stub that does not
  parse outside its blocks, or a manual block that does not parse on its own is an ERROR
  naming the line, and the file is left exactly as it was.
* Line endings and a BOM are kept. With generated regions every byte outside them is kept and
  each region is written with its begin marker's line ending; with manual blocks only, the
  whole stub gets the existing file's line ending.

Python API
----------

.. code-block:: python

   stubpy.generate("src/mypkg", "stubs", config=stubpy.Config(merge="always"))

:mod:`stubpy.merge` has the pieces: ``merge_stubs(existing, generated)`` returns a
``MergeResult`` (``text``, ``notes``, ``ok``) or raises ``MergeError``; ``read_and_merge(path,
generated)`` does the same for a file and turns errors into notes; ``has_markers`` tells
whether ``"auto"`` would merge into a stub; ``wrap_generated`` adds generated-region markers.

See also: :ref:`merge <config-merge>`, :doc:`ci`.
