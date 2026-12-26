# drawlib (stubpy corpus)

A deliberately small slice of an SVG writer, kept only as real-world input for
stubpy's tests (`tests/integration/corpora/test_drawlib_corpus.py`) and
`python scripts/dev.py stubpy corpus`. The real library is the separate
`drawlib` project; this copy is not meant to be installed or used.

It keeps the constructs stubpy has to handle: deep cooperative `**kwargs`
mixin chains, `cls()` factories, shortcut methods with function-local imports,
operators with `@overload` and their reflected / in-place forms, lowercase
class aliases, Generic / ParamSpec / Concatenate, Protocol and ABC, dataclasses
(`InitVar`, `kw_only`), NamedTuple, TypedDict, enum flavours, descriptors,
`__init_subclass__` keywords, `functools.partial` / `lru_cache` /
`singledispatch`, module `__getattr__`, `TYPE_CHECKING` and
`sys.version_info` branches, a version-guarded PEP 695 module, an optional
skia import, async helpers, registry dispatch, `open()` and template
forwarding, `#` inside string defaults, module aliases imported from a private
sibling that only imports them, a module in Cython's pure Python mode
(`import cython as cy`, `x: cy.int`) that runs as plain Python when Cython is
installed, a private name kept in `__all__` and star-imported by its package,
private bases reached as attributes of a sibling module, class decorators
marked by `dataclass_transform` on an overload, unannotated
overrides of a base `ClassVar` under a metaclass that drops annotations and sets
a base-declared staticmethod on every subclass (and overrides
of a standard library base), decorators typed to return a Protocol or a
`Callable` alias, callable instances as decorators (their `__call__` generic in
a `ParamSpec` or not), a class-body alias of an overloaded method
(`__call__ = register`), a private registry hook that a subclass and a
module-level instance in other modules call, and hidden or non-identifier files that default
excludes skip.
