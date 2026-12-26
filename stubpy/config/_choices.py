"""
The string choices a :class:`Config` option takes: merge mode, union, alias and version-branch styles,
overridden ``Final``, and where parameter types are inferred from defaults.
"""
from __future__ import annotations

from enum import Enum
from typing import Any

from ._renamed import renamed_value_message


class _Choice(str, Enum):
    """A string-valued enum that also accepts its value, case-insensitively."""

    def __str__(self) -> str:
        return self.value

    @classmethod
    def coerce(cls, value: Any, option: str) -> Any:
        """Return the member for *value* (a member or its string value); raise ``ValueError`` otherwise."""
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            for member in cls:
                if member.value == value.strip().lower():
                    return member
        renamed = renamed_value_message(option, value)
        if renamed:
            raise ValueError(f"Invalid {option}: {renamed}")
        allowed = ", ".join(repr(m.value) for m in cls)
        raise ValueError(f"Invalid {option}: {value!r}; expected one of {allowed}")


class Merge(_Choice):
    """Whether the generated stub is merged into an existing ``.pyi``.

    Attributes
    ----------
    AUTO
        Merge only into a stub that has ``# stubpy:`` markers, otherwise
        overwrite it.  The default.
    ALWAYS
        Merge into every stub: a new stub is wrapped in generated markers and
        one without markers is left alone.
    NEVER
        Overwrite the stub, markers or not.

    Examples
    --------
    >>> Merge("never") is Merge.NEVER
    True
    >>> str(Merge.AUTO)
    'auto'
    """
    AUTO = "auto"
    ALWAYS = "always"
    NEVER = "never"


class UnionStyle(_Choice):
    """How unions are written.

    Attributes
    ----------
    MODERN
        PEP 604: ``int | None``.  The default.
    LEGACY
        ``Optional[int]`` and ``Union[int, str]``.

    Examples
    --------
    >>> UnionStyle("legacy") is UnionStyle.LEGACY
    True
    >>> str(UnionStyle.MODERN)
    'modern'
    """
    MODERN = "modern"
    LEGACY = "legacy"


class AliasStyle(_Choice):
    """How type aliases are written.

    Attributes
    ----------
    LEGACY
        ``Name: TypeAlias = rhs``.  The default.
    PEP695
        ``type Name = rhs`` (readable by Python 3.12+ tools).
    AUTO
        ``PEP695`` when stubpy runs on Python 3.12+, else ``LEGACY``.

    Examples
    --------
    >>> AliasStyle("pep695") is AliasStyle.PEP695
    True
    >>> str(AliasStyle.LEGACY)
    'legacy'
    """
    LEGACY = "legacy"
    PEP695 = "pep695"
    AUTO = "auto"


class VersionBranches(_Choice):
    """What happens to ``if`` statements testing ``sys.version_info`` or ``sys.platform``.

    Attributes
    ----------
    EMIT
        Copy the ``if`` / ``elif`` / ``else`` into the stub, each branch with
        the stubs of the names it defines, as typeshed does.  The default.
    RESOLVE
        Keep only the branch the running interpreter takes.

    Examples
    --------
    >>> VersionBranches("resolve") is VersionBranches.RESOLVE
    True
    >>> str(VersionBranches.EMIT)
    'emit'
    """
    EMIT = "emit"
    RESOLVE = "resolve"


class OverriddenFinal(_Choice):
    """What happens to a class attribute the source marks ``Final`` while a subclass overrides it.

    Type checkers reject overriding a ``Final`` attribute, and a ``Final`` one overriding a
    writable attribute of a base.

    Attributes
    ----------
    DROP
        Declare the attribute with its plain type and warn.  The default.
    KEEP
        Keep the author's ``Final``.

    Examples
    --------
    >>> OverriddenFinal("keep") is OverriddenFinal.KEEP
    True
    >>> str(OverriddenFinal.DROP)
    'drop'
    """
    DROP = "drop"
    KEEP = "keep"


class DefaultInference(_Choice):
    """Which unannotated parameters get the type of their default (``x=0`` gives ``x: int = 0``).

    Attributes
    ----------
    SOURCE
        Python functions and Cython ``binding=True`` functions only.  The
        default.  Other compiled callables state their signature as text
        (``__text_signature__`` or a docstring line such as
        ``float64(value=0, /)``) whose defaults are often placeholders, so
        their untyped parameters stay untyped.
    ALL
        Compiled callables too.

    Examples
    --------
    >>> DefaultInference("all") is DefaultInference.ALL
    True
    >>> str(DefaultInference.SOURCE)
    'source'
    """
    SOURCE = "source"
    ALL = "all"
