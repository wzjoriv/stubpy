"""
Merge compiled overloads that type checkers cannot tell apart.
"""
from __future__ import annotations

import dataclasses

from stubpy.analysis.harvest.models import FunctionInfo

_ANNOTATED = "Annotated["


def strip_annotated(text: str | None) -> str | None:
    """*text* with every ``Annotated[T, ...]`` replaced by ``T``: what a type checker compares.

    Examples
    --------
    >>> strip_annotated("Annotated[numpy.typing.ArrayLike, numpy.int64]")
    'numpy.typing.ArrayLike'
    >>> strip_annotated("list[Annotated[int, 'px']] | None")
    'list[int] | None'
    """
    if not text or _ANNOTATED not in text:
        return text
    start = text.index(_ANNOTATED)
    depth, first_end, i = 0, None, start + len(_ANNOTATED)
    for i in range(start + len(_ANNOTATED), len(text)):
        ch = text[i]
        if ch in "[(":
            depth += 1
        elif ch in "])":
            if depth == 0:
                break
            depth -= 1
        elif ch == "," and depth == 0 and first_end is None:
            first_end = i
    inner = text[start + len(_ANNOTATED):first_end if first_end is not None else i]
    return strip_annotated(text[:start] + inner.strip() + text[i + 1:])


def _key(info: FunctionInfo) -> tuple:
    return tuple((p.name, p.kind, strip_annotated(p.annotation_str), p.default_repr) for p in info.raw_params)


def _merged(group: list[FunctionInfo]) -> FunctionInfo:
    """One signature for *group*; an ``Annotated`` survives only where every variant spells it the same."""
    params = []
    for column in zip(*(info.raw_params for info in group), strict=True):
        texts = {p.annotation_str for p in column}
        first = column[0]
        params.append(first if len(texts) == 1 else dataclasses.replace(
            first, annotation_str=strip_annotated(first.annotation_str)))
    returns = list(dict.fromkeys(info.raw_return_annotation for info in group))
    if None in returns or "Any" in returns:
        return dataclasses.replace(group[0], raw_params=params, raw_return_annotation=None if None in returns else "Any")
    return dataclasses.replace(group[0], raw_params=params, raw_return_annotation=" | ".join(returns))


def merge_indistinguishable(infos: list[FunctionInfo]) -> list[FunctionInfo]:
    """Collapse overloads that differ only in ``Annotated`` metadata into one signature.

    pybind11 writes one overload per dtype (``Annotated[ArrayLike, numpy.int64]``,
    ``Annotated[ArrayLike, numpy.float64]``); a type checker ignores the metadata, sees the same
    signature twice and reports the later ones as unreachable. Such overloads cannot be told apart,
    so they become one signature returning the union of their returns (``float | int``): less precise,
    but what a checker can actually decide.

    Examples
    --------
    >>> from stubpy.analysis.harvest.models import RawParam
    >>> def f(dtype, returns="None"):
    ...     a = RawParam("a", "POSITIONAL_ONLY", annotation_str=f"Annotated[ArrayLike, {dtype}]")
    ...     return FunctionInfo("read", 1, raw_params=[a], raw_return_annotation=returns)
    >>> merged = merge_indistinguishable([f("int64"), f("float64"), f("int8", "int")])
    >>> [(m.raw_params[0].annotation_str, m.raw_return_annotation) for m in merged]
    [('ArrayLike', 'None | int')]
    """
    groups: dict[tuple, list[FunctionInfo]] = {}
    for info in infos:
        groups.setdefault(_key(info), []).append(info)
    return [_merged(group) if len(group) > 1 else group[0] for group in groups.values()]

