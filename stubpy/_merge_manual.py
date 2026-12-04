"""
Manual blocks: re-insert the user's ``# stubpy: manual begin/end`` blocks into a freshly generated stub.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

from ._constants import MANUAL_END_MARKER
from ._merge_regions import MergeError, _parse_generated, _placeholders, _Region, _scope_of, _skeleton
from ._merge_units import names_bound

_Scope = tuple[str, ...]


@dataclass
class _Plan:
    """Edits to the generated lines: insertions before a line, dropped lines and rewritten lines."""
    inserts: dict[int, list[tuple[int, int, list[str]]]] = field(default_factory=dict)
    dropped: set[int] = field(default_factory=set)
    rewritten: dict[int, str] = field(default_factory=dict)
    tail: list[str] = field(default_factory=list)
    notes: list[tuple[str, str]] = field(default_factory=list)

    def insert(self, at: int, depth: int, lines: list[str]) -> None:
        slot = self.inserts.setdefault(at, [])
        slot.append((-depth, len(slot), lines))

    def render(self, gen: list[str]) -> str:
        out: list[str] = []
        for i in range(len(gen) + 1):
            for _, _, lines in sorted(self.inserts.get(i, [])):
                out.extend(lines)
            if i < len(gen) and i not in self.dropped:
                out.append(self.rewritten.get(i, gen[i]))
        return "".join(out + self.tail)


def merge_manual(lines: list[str], blocks: list[_Region], generated: str) -> tuple[str, list[tuple[str, str]]]:
    """The generated stub with every manual block put back in its scope.

    A definition in a manual block replaces the generated definitions of the same name in that
    scope, and the block takes their place; otherwise the block follows the generated twin of the
    statement it followed, opens the scope if it opened it, or closes the scope.  A block whose
    class is no longer generated is kept at the end of the module with a warning.  Returns the
    text (with ``\\n`` line endings) and ``(level, message)`` notes.
    """
    tree = _skeleton(lines, blocks, "manual blocks")
    gen_tree, gen_lines = _parse_generated(generated)
    gen = [ln.rstrip("\r\n") + "\n" for ln in gen_lines]
    holes = _placeholders(blocks)
    by_scope: dict[_Scope, list[int]] = {}
    scopes: dict[_Scope, ast.Module | ast.ClassDef] = {}
    for k, b in enumerate(blocks):
        scope, path = _scope_of(tree, b.begin + 1)
        by_scope.setdefault(path, []).append(k)
        scopes[path] = scope
    plan = _Plan()
    for path in sorted(by_scope, key=len):
        members = by_scope[path]
        target = _generated_scope(gen_tree, path, plan.dropped)
        if target is None:
            for k in members:
                plan.tail.extend(_reindent(lines, blocks[k], ""))
                plan.notes.append(("warning", f"the manual block on line {blocks[k].begin + 1} belongs to class "
                                              f"{'.'.join(path)}, which is no longer generated; it is kept at "
                                              "the end of the module"))
            continue
        _place(plan, lines, blocks, members, scopes[path], holes, target, gen, path)
    return plan.render(gen), plan.notes


def _generated_scope(tree: ast.Module, path: _Scope, dropped: set[int]) -> ast.Module | ast.ClassDef | None:
    """The generated module or class at *path*; ``None`` when it is missing or was dropped."""
    node: ast.Module | ast.ClassDef = tree
    for name in path:
        inner = next((s for s in node.body if isinstance(s, ast.ClassDef) and s.name == name), None)
        if inner is None or inner.lineno - 1 in dropped:
            return None
        node = inner
    return node


def _members(body: list[ast.stmt]) -> list[ast.stmt]:
    return [s for s in body if not isinstance(s, ast.Pass)
            and not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]


def _start(stmt: ast.stmt) -> int:
    """0-based index of the statement's first line, decorators included."""
    return min([stmt.lineno, *(d.lineno for d in getattr(stmt, "decorator_list", []))]) - 1


def _defined(lines: list[str], block: _Region) -> set[str]:
    """The names a block defines (imports excluded)."""
    body = "".join(ln[len(block.indent):] if ln.startswith(block.indent) else ln.lstrip()
                   for ln in lines[block.begin + 1:block.end])
    try:
        stmts = ast.parse(body).body
    except SyntaxError as exc:
        raise MergeError(f"the manual block on line {block.begin + 1} does not parse: {exc}") from exc
    return {n for s in stmts if not isinstance(s, (ast.Import, ast.ImportFrom)) for n in names_bound(s)}


def _reindent(lines: list[str], block: _Region, indent: str) -> list[str]:
    """The block's lines, markers included, moved from its indent to *indent* with ``\\n`` endings.

    A block closed only by the next begin marker or the end of the file gets its end marker.
    """
    out = []
    for ln in lines[block.begin:block.last + 1]:
        ln = ln.rstrip("\r\n").lstrip("\ufeff")
        out.append(indent + ln[len(block.indent):] + "\n" if ln.strip() else "\n")
    if not block.closed:
        out.append(f"{indent}{MANUAL_END_MARKER}\n")
    return out


def _place(plan: _Plan, lines: list[str], blocks: list[_Region], members: list[int],
           old: ast.Module | ast.ClassDef, holes: set[int], target: ast.Module | ast.ClassDef,
           gen: list[str], path: _Scope) -> None:
    """Plan the blocks of one scope: drop their generated twins and choose where each block goes."""
    depth = len(path)
    if isinstance(target, ast.ClassDef):
        first = target.body[0]
        if first.lineno == target.lineno:
            row = target.lineno - 1
            rest = gen[row][first.col_offset:].strip()
            indent = " " * (target.col_offset + 4)
            plan.rewritten[row] = gen[row][:first.col_offset].rstrip() + "\n" + (
                f"{indent}{rest}\n" if rest != "..." else "")
            stmts: list[ast.stmt] = []
            end = row + 1
        else:
            indent = " " * first.col_offset
            stmts = _members(target.body)
            end = target.end_lineno or target.lineno
    else:
        indent, stmts, end = "", _members(target.body), len(gen)
    defined = {k: _defined(lines, blocks[k]) for k in members}
    every = set().union(*defined.values())
    replaced: dict[int, int] = {}
    where = ".".join(path) + "." if path else ""
    for stmt in stmts:
        names = names_bound(stmt)
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) or not names & every:
            continue
        if not names <= every:
            raise MergeError(f"the generated statement on line {stmt.lineno} binds {', '.join(sorted(names))}, "
                             f"but a manual block defines only {', '.join(sorted(names & every))}; move all of "
                             "them into the manual block")
        plan.dropped.update(range(_start(stmt), stmt.end_lineno or stmt.lineno))
        for k in members:
            if names & defined[k]:
                replaced.setdefault(k, _start(stmt))
        plan.notes.append(("info", f"{where}{', '.join(sorted(names))} is defined in a manual block; "
                                   "the generated definition is left out"))
    opening = _opening(target, end)
    placed: dict[int, int] = {}
    previous: ast.stmt | None = None
    for stmt in old.body:
        if isinstance(stmt, ast.Pass) and stmt.lineno in holes:
            k = next(m for m in members if blocks[m].begin + 1 == stmt.lineno)
            placed[k] = _position(k, replaced, previous, blocks, placed, stmts, opening, end)
            plan.insert(placed[k], depth, _reindent(lines, blocks[k], indent))
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        previous = stmt


def _position(k: int, replaced: dict[int, int], previous: ast.stmt | None, blocks: list[_Region],
              placed: dict[int, int], stmts: list[ast.stmt], opening: int, end: int) -> int:
    """The generated line a block is inserted before."""
    if k in replaced:
        return replaced[k]
    if previous is None:
        return opening
    if isinstance(previous, ast.Pass):
        j = next((m for m in placed if blocks[m].begin + 1 == previous.lineno), None)
        if j is not None:
            return placed[j]
    names = names_bound(previous)
    twin = [s for s in stmts if names_bound(s) & names]
    if twin:
        return twin[-1].end_lineno or twin[-1].lineno
    return end


def _opening(target: ast.Module | ast.ClassDef, end: int) -> int:
    """Where a block that opened its scope goes: after a leading docstring and ``__future__`` imports."""
    at = target.lineno if isinstance(target, ast.ClassDef) else 0
    for stmt in target.body:
        lead = (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
                or isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__")
        if not lead:
            break
        at = stmt.end_lineno or stmt.lineno
    return min(at, end)
