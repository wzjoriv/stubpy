"""Annotations naming a private alias whose value forward-references a class the module never imports."""
from ._internal._meta import MetaLike

EMPTY: MetaLike = ()


def send(meta: MetaLike | None = None) -> MetaLike:
    return meta or EMPTY
