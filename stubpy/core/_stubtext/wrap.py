"""
Signature layout by width: a ``def`` stays on one line when it fits ``line_length``, else one parameter per line.
"""
from __future__ import annotations

import ast
import io
import textwrap
import tokenize

_OPEN = "([{"
_CLOSE = ")]}"


def fit_signatures(text: str, width: int) -> str:
    """Return the stub *text* with every ``def`` laid out for *width* columns.

    A multi-line signature whose one-line form fits is joined; a one-line signature longer than *width* is split
    with one parameter per line and a trailing comma. Signatures holding comments are left as they are, and
    *width* ``0`` leaves the text unchanged.

    Examples
    --------
    >>> print(fit_signatures("def f(\\n    a: int,\\n    b: int,\\n    c: int,\\n) -> int: ...\\n", 88), end="")
    def f(a: int, b: int, c: int) -> int: ...
    >>> print(fit_signatures("def f(alpha: int, beta: int) -> int: ...\\n", 30), end="")
    def f(
        alpha: int,
        beta: int,
    ) -> int: ...
    """
    if width <= 0:
        return text
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text
    lines = text.splitlines(keepends=True)
    spans = sorted(_header_spans(tree, lines), reverse=True)
    for first, last in spans:
        header = lines[first:last + 1]
        if any(_has_comment(line) for line in header):
            continue
        replacement = _joined(header) if last > first else _split(header[0], width)
        if replacement is None:
            continue
        if last > first and len(replacement.rstrip("\r\n")) > width:
            continue
        lines[first:last + 1] = [replacement]
    return "".join(lines)


def _header_spans(tree: ast.Module, lines: list[str]) -> list[tuple[int, int]]:
    """``(first, last)`` 0-based line indexes of each ``def`` header that ends in ``: ...`` on its last line."""
    spans = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = node.body[0] if node.body else None
        if not (isinstance(body, ast.Expr) and isinstance(body.value, ast.Constant) and body.value.value is ...):
            continue
        first = node.lineno - 1
        last = body.lineno - 1
        if body.lineno != body.end_lineno or not lines[last].rstrip().endswith(": ..."):
            continue
        spans.append((first, last))
    return spans


def _has_comment(line: str) -> bool:
    """True when *line* holds a comment (a ``#`` inside a string does not count)."""
    if "#" not in line:
        return False
    try:
        return any(t.type == tokenize.COMMENT for t in tokenize.generate_tokens(io.StringIO(line).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return True  # a line of a longer statement: assume the worst, leave the signature alone


def _joined(header: list[str]) -> str | None:
    """The one-line form of a multi-line ``def name(`` / params / ``) -> R: ...`` header, or ``None``."""
    first = header[0].rstrip("\r\n")
    ending = header[-1][len(header[-1].rstrip("\r\n")):]
    if not first.endswith("("):
        return None
    params = " ".join(line.strip() for line in header[1:-1]).rstrip(",")
    tail = header[-1].strip()
    if not tail.startswith(")"):
        return None
    joined = f"{first}{params}{tail}"
    try:
        ast.parse(joined.strip())
    except SyntaxError:
        return None
    return joined + ending  # the last line of the text may have no newline: add none


def _split(line: str, width: int) -> str | None:
    """A long one-line ``def`` split into one parameter per line, or ``None`` when it fits or has no parameters."""
    body = line.rstrip("\r\n")
    ending = line[len(body):]
    newline = ending or "\n"
    if len(body) <= width:
        return None
    open_at = body.find("(")
    close_at = _matching(body, open_at)
    if open_at < 0 or close_at is None or close_at == open_at + 1:
        return None
    indent = body[:len(body) - len(body.lstrip())]
    params = _top_level_split(body[open_at + 1:close_at])
    if params is None:
        return None
    inner = indent + "    "
    out = [body[:open_at + 1]] + [f"{inner}{p.strip()}," for p in params] + [f"{indent}{body[close_at:]}"]
    text = newline.join(out) + ending
    return text if _parses(text) else None


def _parses(text: str) -> bool:
    """True when *text* (an indented ``def`` header and body) parses; a rewrite that would not is never made."""
    try:
        ast.parse(textwrap.dedent(text))
    except SyntaxError:
        return False
    return True


def _matching(text: str, open_at: int) -> int | None:
    """The index of the bracket closing the one at *open_at*, skipping strings."""
    depth, quote = 0, None
    for i in range(open_at, len(text)):
        ch = text[i]
        if quote:
            if ch == quote and text[i - 1] != "\\":
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            depth -= 1
            if depth == 0:
                return i
    return None


def _top_level_split(params: str) -> list[str] | None:
    """*params* split at commas outside brackets and strings."""
    parts, depth, quote, start = [], 0, None, 0
    for i, ch in enumerate(params):
        if quote:
            if ch == quote and params[i - 1] != "\\":
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(params[start:i])
            start = i + 1
    tail = params[start:]
    if tail.strip():
        parts.append(tail)
    return [p for p in parts if p.strip()] or None
