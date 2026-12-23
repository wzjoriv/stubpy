"""
Whether a class is an enum for type checkers, read from its source bases through imports and aliases.
"""
from __future__ import annotations

from stubpy._constants import ENUM_BASE_NAMES
from stubpy.analysis.harvest.models import ClassInfo

from .index import SourceIndex, SourceModule

_MAX_HOPS = 12


def enum_by_source(index: SourceIndex, module: SourceModule, info: ClassInfo) -> bool:
    """True when a base of *info* (in *module*) names an :mod:`enum` class, following imports, ``Name = Other``
    aliases and the run's own enum subclasses: ``class P(FastFlag)`` with ``FastFlag = IntFlag`` under
    ``if TYPE_CHECKING:`` and something else at run time."""
    return any(_names_enum(index, module, b.split("[")[0], 0) for b in info.bases if "=" not in b)


def _names_enum(index: SourceIndex, module: SourceModule, text: str, hops: int) -> bool:
    if hops > _MAX_HOPS or not text:
        return False
    head, _, rest = text.partition(".")
    symbols = module.symbols
    if rest:  # ``enum.IntFlag`` or ``pkg.mod.Name`` through an imported module
        imp = next((i for i in reversed(symbols.imports) if i.module is None and (i.asname or i.name.split(".")[0]) == head),
                   None)
        if imp is None:
            return False
        dotted = f"{imp.name}.{rest}" if imp.asname else text
        owner_name, _, name = dotted.rpartition(".")
        if owner_name == "enum":
            return name in ENUM_BASE_NAMES
        owner = index.import_from(module, owner_name)
        return owner is not None and _names_enum(index, owner, name, hops + 1)
    cls = next((c for c in reversed(symbols.classes) if c.name == head), None)
    if cls is not None:
        return any(_names_enum(index, module, b.split("[")[0], hops + 1) for b in cls.bases if "=" not in b)
    for imp in reversed(symbols.imports):
        if imp.module is not None and imp.name != "*" and imp.local == head:
            if imp.module == "enum":
                return imp.name in ENUM_BASE_NAMES
            owner = index.import_from(module, imp.module)
            return owner is not None and _names_enum(index, owner, imp.name, hops + 1)
    alias = next((t.source_str for t in reversed(symbols.typevar_decls) if t.name == head and t.kind == "TypeAlias"),
                 None)
    if alias is None:
        alias = next((v.value_repr for v in reversed(symbols.variables) if v.name == head), None)
    if alias and alias.replace(".", "").isidentifier():
        return _names_enum(index, module, alias, hops + 1)
    return False
