"""
The layout ruff gives ``.pyi`` files (its stub style, as typeshed writes them), applied to a finished stub:
double-quoted strings, one-line empty class bodies, stub blank-line rules and wrapped long imports.

Every rewrite is checked to parse; anything the pass does not understand is left as it is.
"""
from __future__ import annotations

import ast
import io
import textwrap
import tokenize

_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def pyi_style(text: str, width: int = 88) -> str:
    """Return the stub *text* in ruff's stub layout.

    Examples
    --------
    >>> print(pyi_style("T = TypeVar('T')\\nclass E(Exception):\\n    ...\\ndef f(): ...\\n\\ndef g(): ...\\n"), end="")
    T = TypeVar("T")
    <BLANKLINE>
    class E(Exception): ...
    <BLANKLINE>
    def f(): ...
    def g(): ...
    """
    for step in (_double_quotes, _one_line_classes, _blank_lines):
        changed = step(text)
        if changed != text and _parses(changed):
            text = changed
    if width > 0:
        for step in (_wrap_imports, lambda t: _split_long_unions(t, width), lambda t: _explode_long_lines(t, width)):
            changed = step(text, width) if step is _wrap_imports else step(text)
            if _parses(changed):
                text = changed
    return text


def _split_long_unions(text: str, width: int) -> str:
    """``X: TypeAlias = A | B | ...`` longer than *width*: the right side in parentheses, on one line when it fits
    there, else one member per line starting with ``|`` (ruff's layout)."""
    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body):]
        split = _assignment_value(body) if len(body) > width and "#" not in body else None
        members = _top_level_union(split[1]) if split else None
        if not split or not members or len(members) < 2:
            out.append(line)
            continue
        head, value = split
        indent = body[:len(body) - len(body.lstrip())]
        newline = ending or "\n"
        inner = f"{indent}    {value.strip()}"
        if len(inner) <= width:
            parts = [f"{head}(", inner, f"{indent})"]
        else:
            parts = [f"{head}(", f"{indent}    {members[0].strip()}"]
            parts += [f"{indent}    | {m.strip()}" for m in members[1:]] + [f"{indent})"]
        out.append(newline.join(parts) + ending)
    return "".join(out)


def _assignment_value(line: str) -> tuple[str, str] | None:
    """``(head up to and including " = ", value)`` for a one-line assignment, else ``None``."""
    depth, quote = 0, None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and line[i:i + 3] == " = ":
            return line[:i + 3], line[i + 3:]
    return None


def _top_level_union(value: str) -> list[str] | None:
    """The members of a ``|`` union at bracket depth 0 in *value*, or ``None`` without one."""
    parts, depth, quote, start = [], 0, None, 0
    for i, ch in enumerate(value):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "|" and depth == 0:
            parts.append(value[start:i])
            start = i + 1
    parts.append(value[start:])
    return parts if len(parts) > 1 else None


def _explode_long_lines(text: str, width: int) -> str:
    """A one-line statement longer than *width* split at its last top-level bracket, one item per line with a
    trailing comma (``Literal[...]``, ``__all__ = [...]``, a class's bases): the form ruff keeps as it is."""
    from .wrap import _matching, _top_level_split

    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body):]
        if len(body) <= width or body.lstrip().startswith(("#", "def ", "async def ", "@")) or "#" in body:
            out.append(line)
            continue
        opens = _top_level_opens(body)
        replaced = None
        for open_at in reversed(opens):
            close_at = _matching(body, open_at)
            items = _top_level_split(body[open_at + 1:close_at]) if close_at and close_at > open_at + 1 else None
            if not items or len(items) < 2:
                continue
            indent = body[:len(body) - len(body.lstrip())]
            newline = ending or "\n"
            parts = [body[:open_at + 1]] + [f"{indent}    {i.strip()}," for i in items] + [f"{indent}{body[close_at:]}"]
            candidate = newline.join(parts) + ending
            probe = textwrap.dedent(candidate) if indent else candidate
            if probe.rstrip().endswith(":"):
                probe = probe.rstrip() + " ..."  # a class header: its body follows on later lines
            try:
                ast.parse(probe)
            except SyntaxError:
                continue
            replaced = candidate
            break
        out.append(replaced or line)
    return "".join(out)


def _top_level_opens(text: str) -> list[int]:
    """Indexes of the brackets opened at nesting depth 0 (outside strings)."""
    opens, depth, quote = [], 0, None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote and text[i - 1] != "\\":
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in "([{":
            if depth == 0:
                opens.append(i)
            depth += 1
        elif ch in ")]}":
            depth -= 1
    return opens


def _parses(text: str) -> bool:
    try:
        ast.parse(text)
    except SyntaxError:
        return False
    return True


def _double_quotes(text: str) -> str:
    """Single-quoted strings as double-quoted ones, unless the string holds a double quote (ruff's choice)."""
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text
    lines = text.splitlines(keepends=True)
    edits = []
    for tok in tokens:
        if tok.type != tokenize.STRING or tok.start[0] != tok.end[0]:
            continue
        literal = tok.string
        prefix = literal[:len(literal) - len(literal.lstrip("rRbBuU"))]
        body = literal[len(prefix):]
        if len(body) < 2 or body[0] != "'" or body.startswith("'''") or "f" in prefix.lower():
            continue
        inner = body[1:-1]
        if '"' in inner:
            continue
        if "r" not in prefix.lower():
            inner = inner.replace("\\'", "'")
        edits.append((tok.start, tok.end, f'{prefix}"{inner}"'))
    for (row, col), (_, end_col), new in sorted(edits, reverse=True):
        line = lines[row - 1]
        lines[row - 1] = line[:col] + new + line[end_col:]
    return "".join(lines)


def _one_line_classes(text: str) -> str:
    """``class E(Base):`` with a body of only ``...`` on the next line, joined: ``class E(Base): ...``."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text
    lines = text.splitlines(keepends=True)
    spans = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or len(node.body) != 1:
            continue
        only = node.body[0]
        if not (isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant) and only.value.value is ...):
            continue
        header_end = only.lineno - 1  # the body sits on its own line just below the header
        if header_end < node.lineno or only.lineno != only.end_lineno:
            continue
        header = lines[header_end - 1].rstrip("\r\n")
        if not header.endswith(":") or lines[only.lineno - 1].strip() != "...":
            continue
        spans.append((header_end, only.lineno))
    for header_end, body_line in sorted(spans, reverse=True):
        ending = lines[body_line - 1][len(lines[body_line - 1].rstrip("\r\n")):]
        lines[header_end - 1:body_line] = [lines[header_end - 1].rstrip("\r\n") + " ..." + ending]
    return "".join(lines)


def _start(node: ast.stmt) -> int:
    decorators = getattr(node, "decorator_list", None) or []
    return min([node.lineno, *(d.lineno for d in decorators)])


def _wanted(prev: ast.stmt, cur: ast.stmt, top: bool, existing: int) -> int:
    """Blank lines ruff puts between two statements of one body in a stub."""
    prev_def, cur_def = isinstance(prev, _DEFS), isinstance(cur, _DEFS)
    imports = (ast.Import, ast.ImportFrom)
    if isinstance(prev, imports) and not isinstance(cur, imports):
        return 1
    if top:
        if isinstance(prev, ast.ClassDef) and isinstance(cur, ast.ClassDef) and _one_line(prev) and _one_line(cur):
            return 0
        if isinstance(prev, ast.ClassDef) or isinstance(cur, ast.ClassDef):
            return 1
        if prev_def and cur_def:
            return 0 if _stub_body(prev) else 1
        if prev_def or cur_def:
            return 1
        return min(existing, 1)
    if isinstance(prev, ast.ClassDef):
        return 0 if isinstance(cur, ast.ClassDef) and _one_line(prev) and _one_line(cur) else 1
    if prev_def and (cur_def or not isinstance(cur, ast.ClassDef)):
        return 0
    return min(existing, 1)


def _stub_body(node: ast.stmt) -> bool:
    """True for a ``def`` whose body is only ``...`` (a docstring body gets a blank line after it)."""
    body = getattr(node, "body", [])
    return len(body) == 1 and isinstance(body[0], ast.Expr) and getattr(body[0].value, "value", None) is Ellipsis


def _one_line(node: ast.stmt) -> bool:
    return node.lineno == node.end_lineno


def _blank_lines(text: str) -> str:
    """Blank lines between statements as ruff writes stubs; gaps holding comments are left alone."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text
    lines = text.splitlines(keepends=True)
    edits: list[tuple[int, int, int]] = []

    def walk(body: list[ast.stmt], top: bool) -> None:
        for prev, cur in zip(body, body[1:], strict=False):
            first_blank, next_start = prev.end_lineno or prev.lineno, _start(cur) - 1
            gap = lines[first_blank:next_start]
            if any(line.strip() for line in gap):
                continue
            want = _wanted(prev, cur, top, len(gap))
            if want != len(gap):
                edits.append((first_blank, next_start, want))
        for node in body:
            if isinstance(node, ast.ClassDef):
                walk(node.body, False)
            elif isinstance(node, ast.If):
                walk(node.body, top)
                walk(node.orelse, top)

    walk(tree.body, True)
    newline = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    for first, end, want in sorted(edits, reverse=True):
        lines[first:end] = [newline] * want
    return "".join(lines)


def _wrap_imports(text: str, width: int) -> str:
    """``from m import a, b, c`` longer than *width* as one name per line in parentheses, with a trailing comma."""
    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body):]
        if len(body) <= width or not body.startswith("from ") or " import " not in body or body.endswith("("):
            out.append(line)
            continue
        head, names = body.split(" import ", 1)
        items = [n.strip() for n in names.strip("()").split(",") if n.strip()]
        if len(items) < 2 or "#" in names:
            out.append(line)
            continue
        newline = ending or "\n"
        out.append(f"{head} import ({newline}" + "".join(f"    {n},{newline}" for n in items) + f"){ending}")
    return "".join(out)
