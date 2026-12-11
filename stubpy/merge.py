"""
Incremental stub updates: refresh the generated regions of a ``.pyi`` and keep its manual blocks.
Generated regions (``# stubpy: generated begin`` / ``end``) are rewritten and everything outside them is kept byte for
byte; a stub with only manual blocks (``# stubpy: manual begin`` / ``end``) is regenerated with each block put back.
A result that does not parse is never returned.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from ._constants import BEGIN_MARKER, END_MARKER, MANUAL_BEGIN_MARKER, MANUAL_END_MARKER
from ._merge_manual import merge_manual
from ._merge_regions import (
    MergeError,
    _body,
    _distribute,
    _hand_names,
    _has_regions_inside,
    _marker,
    _old_names,
    _parse_generated,
    _placeholders,
    _regions,
    _scope_of,
    _skeleton,
    _unclosed_at_end,
)
from ._merge_units import Unit, generated_units, scope_body

__all__ = [
    "BEGIN_MARKER",
    "END_MARKER",
    "MANUAL_BEGIN_MARKER",
    "MANUAL_END_MARKER",
    "MergeError",
    "MergeNote",
    "MergeResult",
    "has_markers",
    "merge_stubs",
    "read_and_merge",
    "wrap_generated",
]

@dataclass(frozen=True)
class MergeNote:
    """One message from a merge.

    Parameters
    ----------
    level : str
        ``"info"``, ``"warning"`` or ``"error"``.
    message : str
        Human-readable description.

    Examples
    --------
    >>> MergeNote("info", "merged").level
    'info'
    """
    level: str
    message: str


@dataclass(frozen=True)
class MergeResult:
    """The outcome of a merge: the text to write and the notes it produced.

    Parameters
    ----------
    text : str or None
        The merged stub; ``None`` means leave the file as it is.
    notes : tuple of MergeNote, optional
        Messages from the merge.  Defaults to ``()``.

    Examples
    --------
    >>> MergeResult("x: int\\n").ok
    True
    >>> MergeResult(None, (MergeNote("error", "bad"),)).ok
    False
    """
    text: str | None
    notes: tuple[MergeNote, ...] = ()

    @property
    def ok(self) -> bool:
        """``True`` when no note is an error."""
        return all(n.level != "error" for n in self.notes)


def wrap_generated(content: str) -> str:
    """Wrap *content* in begin/end markers unless it already has one.

    Parameters
    ----------
    content : str
        Stub text.

    Returns
    -------
    str
        *content* between the markers, ending in a newline; unchanged when it
        already contains a marker.

    See Also
    --------
    merge_stubs : Refresh the marked regions of an existing stub.

    Examples
    --------
    >>> wrap_generated("x: int\\n").splitlines()
    ['# stubpy: auto-generated begin', 'x: int', '# stubpy: auto-generated end']
    """
    if any(_marker(ln) for ln in content.splitlines()):
        return content
    body = content if not content or content.endswith("\n") else content + "\n"
    return f"{BEGIN_MARKER}\n{body}{END_MARKER}\n"


def has_markers(text: str) -> bool:
    """Whether *text* has a generated-region or manual-block marker.

    This is how ``incremental = "auto"`` decides to merge into an existing stub.

    Parameters
    ----------
    text : str
        Stub text.

    Returns
    -------
    bool
        ``True`` when any line is a ``# stubpy:`` begin or end marker.

    See Also
    --------
    merge_stubs : The merge a marked stub gets.

    Examples
    --------
    >>> has_markers("# stubpy: manual begin\\nx: int\\n# stubpy: end\\n")
    True
    >>> has_markers("x: int\\n")
    False
    """
    return any(_marker(ln) for ln in text.splitlines())


def merge_stubs(existing: str, generated: str) -> MergeResult:
    """Merge the *generated* stub into *existing*, keeping what the user wrote.

    With generated regions, each region is refreshed and everything outside
    them, manual blocks included, is kept byte for byte; a name defined
    outside the regions wins over its generated twin.  With manual blocks
    only, the result is *generated* with each block put back in its scope
    (module or class): in place of the generated definitions it overrides,
    else after the generated twin of the statement it followed, else at the
    start or end of the scope where it was.

    Parameters
    ----------
    existing : str
        The current ``.pyi`` text, exactly as read (BOM and line endings kept).
    generated : str
        The fresh stub, with or without markers.

    Returns
    -------
    MergeResult
        The merged text and INFO notes for definitions left out because
        they are written by hand, plus a WARNING for a manual block whose
        class is gone (it is kept at the end of the module).  Without
        markers in *existing* the text is ``None`` (leave the file alone)
        with a WARNING.

    Raises
    ------
    MergeError
        On nested, unbalanced or misaligned markers, a manual block that
        overrides only part of a generated statement, or when the stub
        outside the blocks or the merged result does not parse.

    See Also
    --------
    read_and_merge : Merge into a stub file on disk.

    Examples
    --------
    >>> existing = "# manual\\n# stubpy: auto-generated begin\\nx: int\\n# stubpy: auto-generated end\\n"
    >>> merge_stubs(existing, "y: str\\n").text
    '# manual\\n# stubpy: auto-generated begin\\ny: str\\n# stubpy: auto-generated end\\n'
    >>> existing = "# stubpy: manual begin\\ndef f(x: int) -> int: ...\\n# stubpy: manual end\\n"
    >>> print(merge_stubs(existing, "def f(x): ...\\n\\ndef g() -> None: ...\\n").text, end="")
    # stubpy: manual begin
    def f(x: int) -> int: ...
    # stubpy: manual end
    <BLANKLINE>
    def g() -> None: ...
    """
    bom = "\ufeff" if existing.startswith("\ufeff") else ""
    lines = existing[len(bom):].splitlines(keepends=True)
    found = _regions(lines)
    if not found:
        return MergeResult(None, (MergeNote("warning", _UNMARKED),))
    notes = [MergeNote("warning", msg) for msg in _unclosed_at_end(lines, found)]
    regions = [r for r in found if not r.manual]
    if not regions:
        text, manual_notes = merge_manual(lines, found, generated)
        if lines[0].endswith("\r\n"):
            text = text.replace("\n", "\r\n")
        notes.extend(MergeNote(level, msg) for level, msg in manual_notes)
        return MergeResult(_parsed(bom + text), tuple(notes))
    tree = _skeleton(lines, regions)
    holes = _placeholders(regions)
    gen_tree, gen_lines = _parse_generated(generated)
    by_scope: dict[tuple[str, ...], list[int]] = {}
    scopes: dict[tuple[str, ...], ast.Module | ast.ClassDef] = {}
    for k, r in enumerate(regions):
        scope, path = _scope_of(tree, r.begin + 1)
        by_scope.setdefault(path, []).append(k)
        scopes[path] = scope
    bodies: dict[int, str] = {}
    for path, members in by_scope.items():
        scope = scopes[path]
        hand = _hand_names(scope, holes)
        units: list[Unit] = []
        for unit in generated_units(scope_body(gen_tree, path), gen_lines):
            if unit.names and unit.names <= hand:
                if not unit.is_import and not (path == () and _has_regions_inside(unit, by_scope)):
                    where = ".".join(path) + "." if path else ""
                    notes.append(MergeNote("info", f"{where}{', '.join(sorted(unit.names))} is written by hand "
                                                   "outside the markers; the generated definition is left out"))
                continue
            units.append(unit)
        placed = _distribute(units, [regions[k] for k in members], [_old_names(lines, regions[k]) for k in members])
        only_regions = all(isinstance(s, ast.Pass) and s.lineno in holes for s in scope.body)
        for k, chosen in zip(members, placed, strict=True):
            newline = "\r\n" if lines[regions[k].begin].endswith("\r\n") else "\n"
            bodies[k] = _body(chosen, regions[k].indent, newline, bool(path) and only_regions and k == members[0])
    out: list[str] = []
    cursor = 0
    for k, r in enumerate(regions):
        out.extend(lines[cursor:r.begin + 1])
        out.append(bodies[k])
        cursor = r.end
    out.extend(lines[cursor:])
    return MergeResult(_parsed(bom + "".join(out)), tuple(notes))


def _parsed(text: str) -> str:
    try:
        ast.parse(text.lstrip("\ufeff"))
    except SyntaxError as exc:
        raise MergeError(f"the merged stub would not parse ({exc})") from exc
    return text


_UNTOUCHED = ("the existing stub was left untouched: fix its '# stubpy:' markers, or run with --no-incremental "
              "to overwrite it")


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


_UNMARKED = ("has no '# stubpy: generated begin/end' or '# stubpy: manual begin/end' markers, so it is treated as "
             "hand-written and left unchanged.  Mark the generated part or your own blocks, or delete the file, "
             "to let --incremental update it.")


def read_and_merge(output_path: Path, generated: str) -> MergeResult:
    """Merge *generated* into the stub at *output_path*.

    A missing file gets the wrapped *generated* (the first incremental run).
    A file without markers is left alone with a WARNING; one that cannot be
    merged safely is left alone with an ERROR.

    Parameters
    ----------
    output_path : pathlib.Path
        The stub on disk, read as UTF-8.
    generated : str
        The fresh stub text.

    Returns
    -------
    MergeResult
        The text to write (``None`` to leave the file alone) and the notes.
        Problems are reported as notes, not raised.

    See Also
    --------
    merge_stubs : The merge itself, on text.

    Examples
    --------
    >>> from pathlib import Path
    >>> result = read_and_merge(Path("no_such_dir") / "m.pyi", "x: int\\n")
    >>> result.ok, result.text.splitlines()[0]
    (True, '# stubpy: auto-generated begin')
    """
    if not output_path.exists():
        return MergeResult(wrap_generated(generated), (MergeNote("info", "Incremental update: new marked stub"),))
    try:
        existing = output_path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        return MergeResult(None, (MergeNote("error", f"The existing stub is not UTF-8: {exc}; {_UNTOUCHED}"),))
    try:
        result = merge_stubs(existing, generated)
    except (MergeError, SyntaxError) as exc:
        return MergeResult(None, (MergeNote("error", f"{_capital(str(exc))}; {_UNTOUCHED}"),))
    if result.text is None:
        return MergeResult(None, tuple(MergeNote(n.level, f"{output_path.name} {n.message}") for n in result.notes))
    return MergeResult(result.text, (MergeNote("info", "Incremental update: merged with the existing stub"),
                                     *result.notes))
