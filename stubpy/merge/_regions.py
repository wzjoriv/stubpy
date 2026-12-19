"""
The generated regions of an existing stub: markers, their scopes and the names each one owns.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass

from ._units import Unit, names_bound

_MARKER_RE = re.compile(
    r"^\ufeff?(\s*)#\s*stubpy\s*:?\s*(?:((?:auto[-\s]?)?gen(?:erated)?|manual)\s*)?(begin|end)\s*$", re.IGNORECASE)


class MergeError(ValueError):
    """The existing stub cannot be merged safely.

    Raised for an end marker with nothing open or of the wrong kind, a bare
    begin marker, misaligned markers, or a result that does not parse.

    Examples
    --------
    >>> from stubpy.merge import merge_stubs
    >>> try:
    ...     merge_stubs("x: int\\n# stubpy: end\\n", "x: int\\n")
    ... except MergeError as exc:
    ...     print(exc)
    end marker on line 2 has no begin marker
    """


@dataclass(frozen=True)
class _Region:
    """Lines ``begin`` to ``end`` of a region; ``end`` is its end marker, or the line after it when not *closed*."""
    begin: int
    end: int
    indent: str
    manual: bool = False
    closed: bool = True

    @property
    def last(self) -> int:
        """Index of the region's last line, end marker included."""
        return self.end if self.closed else self.end - 1


def _marker(line: str) -> tuple[str, str, str] | None:
    """``(indent, "begin" | "end", "generated" | "manual" | "")`` for a marker line, else ``None``.

    The kind is ``""`` for a bare ``# stubpy: begin`` or ``# stubpy: end``.
    """
    m = _MARKER_RE.match(line.rstrip("\r\n"))
    if m is None:
        return None
    kind = "" if m.group(2) is None else "manual" if m.group(2).lower() == "manual" else "generated"
    return m.group(1), m.group(3).lower(), kind


def _respelled(line: str) -> str:
    r"""*line* with an ``auto-generated`` marker written as the current ``# stubpy: generated`` spelling.

    Examples
    --------
    >>> _respelled("    # stubpy: auto-generated end\n")
    '    # stubpy: generated end\n'
    """
    m = _MARKER_RE.match(line.rstrip("\r\n"))
    if m is None or not (m.group(2) or "").lower().startswith("auto"):
        return line
    ending = line[len(line.rstrip("\r\n")):]
    return f"{line[:m.end(1)]}# stubpy: generated {m.group(3).lower()}{ending}"


def _regions(lines: list[str]) -> list[_Region]:
    """The generated regions and manual blocks, in order.

    Blocks never nest, so a begin marker closes the open block, and a block still open at the
    end of the file ends there (``closed=False``).  Raises :class:`MergeError` on a bare begin
    marker, an end marker with nothing open or of the wrong kind, an end marker indented unlike
    its begin, or a line inside a block indented less than its begin marker.
    """
    regions: list[_Region] = []
    open_at: int | None = None
    indent = open_kind = ""
    for i, line in enumerate(lines):
        found = _marker(line)
        if found is None:
            if open_at is not None and line.strip() and not line.startswith(indent):
                raise MergeError(f"line {i + 1} is indented less than the {open_kind} begin marker "
                                 f"on line {open_at + 1}")
            continue
        where, action, kind = found
        if action == "begin":
            if not kind:
                raise MergeError(f"the begin marker on line {i + 1} does not say what it begins: write "
                                 "'# stubpy: generated begin' or '# stubpy: manual begin'")
            if open_at is not None:
                regions.append(_Region(open_at, i, indent, open_kind == "manual", closed=False))
            open_at, indent, open_kind = i, where, kind
            continue
        if open_at is None:
            cut = next((r for r in reversed(regions) if not r.closed), None)
            hint = "" if cut is None else (
                f"; the {'manual' if cut.manual else 'generated'} block opened on line {cut.begin + 1} was closed "
                f"by the begin marker on line {cut.end + 1} (blocks cannot nest)")
            raise MergeError(f"end marker on line {i + 1} has no begin marker{hint}")
        if kind and kind != open_kind:
            raise MergeError(f"{kind} end marker on line {i + 1} closes the {open_kind} block opened "
                             f"on line {open_at + 1}")
        if where != indent:
            raise MergeError(f"end marker on line {i + 1} is not indented like its begin marker "
                             f"on line {open_at + 1}")
        regions.append(_Region(open_at, i, indent, open_kind == "manual"))
        open_at = None
    if open_at is not None:
        regions.append(_Region(open_at, len(lines), indent, open_kind == "manual", closed=False))
    return regions


def _unclosed_at_end(lines: list[str], regions: list[_Region]) -> list[str]:
    """Warnings for a block that the end of the file closes."""
    return [f"the {'manual' if r.manual else 'generated'} block opened on line {r.begin + 1} has no end "
            "marker; it ends at the end of the file" for r in regions if r.end == len(lines) and not r.closed]


def _skeleton(lines: list[str], regions: list[_Region], what: str = "marked regions") -> ast.Module:
    """Parse the stub with each region reduced to a ``pass`` placeholder."""
    out = [ln.rstrip("\r\n").lstrip("\ufeff") for ln in lines]
    for r in regions:
        out[r.begin] = f"{r.indent}pass"
        for i in range(r.begin + 1, r.last + 1):
            out[i] = ""
    try:
        return ast.parse("\n".join(out) + "\n")
    except SyntaxError as exc:
        raise MergeError(f"the stub does not parse outside its {what}: {exc}") from exc


def _scope_of(tree: ast.Module, line: int) -> tuple[ast.Module | ast.ClassDef, tuple[str, ...]]:
    """The innermost class (or the module) whose body holds the placeholder on 1-based *line*."""
    node: ast.Module | ast.ClassDef = tree
    path: list[str] = []
    while True:
        inner = next((c for c in node.body if isinstance(c, ast.ClassDef)
                      and c.lineno < line <= (c.end_lineno or c.lineno)), None)
        if inner is None:
            return node, tuple(path)
        node, path = inner, [*path, inner.name]


def _placeholders(regions: list[_Region]) -> set[int]:
    return {r.begin + 1 for r in regions}


def _hand_names(scope: ast.Module | ast.ClassDef, placeholders: set[int]) -> set[str]:
    return {n for s in scope.body if not (isinstance(s, ast.Pass) and s.lineno in placeholders)
            for n in names_bound(s)}


def _old_names(lines: list[str], region: _Region) -> set[str]:
    """The names the region defines now (empty when its body does not parse on its own)."""
    body = "".join(ln[len(region.indent):] if ln.startswith(region.indent) else ln.lstrip()
                   for ln in lines[region.begin + 1:region.end])
    try:
        return {n for s in ast.parse(body).body for n in names_bound(s)}
    except SyntaxError:
        return set()


def _distribute(units: list[Unit], regions: list[_Region], old: list[set[str]]) -> list[list[Unit]]:
    """Give each unit to the region that defined one of its names, else to its predecessor's region."""
    placed: list[list[Unit]] = [[] for _ in regions]
    last = 0
    for unit in units:
        home = next((k for k, names in enumerate(old) if names & unit.names), None)
        if home is None:
            home = 0 if unit.is_import else last
        placed[home].append(unit)
        last = home
    return placed


def _body(units: list[Unit], indent: str, newline: str, needs_body: bool) -> str:
    """The region text: units in order, separated as in the generated stub, re-indented."""
    parts: list[str] = []
    prev: Unit | None = None
    for unit in units:
        if prev is not None:
            parts.append(unit.gap)
        parts.append(unit.text)
        prev = unit
    text = "".join(parts)
    if not text.strip() and needs_body:
        text = "...\n"
    lines = [f"{indent}{ln}" if ln.strip() else "" for ln in text.splitlines()]
    return "".join(ln + newline for ln in lines)


def _has_regions_inside(unit: Unit, by_scope: dict[tuple[str, ...], list[int]]) -> bool:
    return any(path and path[0] in unit.names for path in by_scope)


def _parse_generated(generated: str) -> tuple[ast.Module, list[str]]:
    text = "".join(ln for ln in generated.splitlines(keepends=True) if _marker(ln) is None)
    return ast.parse(text), text.splitlines(keepends=True)
