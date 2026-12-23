"""
Google-style docstring parsing.
"""
from __future__ import annotations

import re

from ._clean import clean_type
from ._scan import Section, Unsure, add_entry
from .models import DocstringTypes, ParamDoc

_GOOGLE_SECTION = re.compile(r"^(?P<indent>\s*)(?P<title>[A-Za-z][A-Za-z ]*?):\s*$")

_GOOGLE_PARAM = re.compile(
    r"^\s+\*{0,2}(?P<name>\w+)\s*\((?P<type>[^()]*(?:\([^()]*\)[^()]*)*?)\)(?:\s*,\s*optional)?\s*:"
)

_GOOGLE_RETURN = re.compile(
    r"^\s+(?P<type>[A-Za-z_][A-Za-z0-9_\[\], |.]*?)\s*:"
)

_PARAM_SECTIONS = (
    "args", "arguments", "parameters", "params",
    "keyword args", "keyword arguments", "other parameters",
)


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    """Split *lines* into sections keyed by lower-cased ``Title:`` at the base indentation."""
    sections: dict[str, list[str]] = {}
    current_title: str | None = None
    current_body: list[str] = []

    base_indent = ""
    for line in lines:
        if line.strip():
            base_indent = line[: len(line) - len(line.lstrip())]
            break

    for line in lines:
        m = _GOOGLE_SECTION.match(line)
        if m and m.group("indent") == base_indent:
            if current_title is not None:
                sections[current_title.lower()] = current_body
            current_title = m.group("title").strip()
            current_body = []
            continue
        if current_title is not None:
            current_body.append(line)
    if current_title is not None:
        sections[current_title.lower()] = current_body
    return sections


def parse_google(doc: str) -> DocstringTypes:
    """Parse parameter and return types from a Google-style docstring."""
    result = DocstringTypes()
    sections = _split_sections(doc.expandtabs(4).splitlines())

    for section_name in _PARAM_SECTIONS:
        for line in sections.get(section_name, []):
            m = _GOOGLE_PARAM.match(line)
            if m:
                pname = m.group("name").strip()
                ptype = clean_type(m.group("type").strip())
                if pname and ptype and pname not in result.params:
                    result.params[pname] = ptype

    for section_name in ("returns", "return", "yields", "yield"):
        for line in sections.get(section_name, []):
            m = _GOOGLE_RETURN.match(line)
            if m:
                ptype = clean_type(m.group("type").strip())
                if ptype and result.returns is None:
                    result.returns = f"Iterator[{ptype}]" if section_name.startswith("yield") else ptype
                break

    return result


_GOOGLE_TITLE = re.compile(r"^(?P<title>[A-Za-z][A-Za-z ]*):\s*$")

_GOOGLE_SECTIONS = frozenset({
    "args", "arguments", "parameters", "params", "keyword args", "keyword arguments", "other parameters",
    "returns", "return", "yields", "yield", "raises", "attributes", "example", "examples", "note", "notes",
    "see also", "warning", "warnings", "todo", "references",
})

_GOOGLE_PARAMS = ("args", "arguments", "parameters", "params", "keyword args", "keyword arguments",
                  "other parameters")

_GOOGLE_ENTRY = re.compile(
    r"^(?P<name>\*{0,2}\w+)\s*(?:\((?P<type>[^()]*(?:\([^()]*\)[^()]*)*)\))?\s*(?:,\s*optional)?\s*:\s?(?P<text>.*)$")


def google_titles(lines: list[str]) -> list[int]:
    """The lines holding a known ``Title:`` at column 0."""
    return [i for i, line in enumerate(lines)
            if (m := _GOOGLE_TITLE.match(line)) and m["title"].strip().lower() in _GOOGLE_SECTIONS]


def scan_google(lines: list[str]) -> Section:
    """The parameter entries of the ``Args:`` sections of *lines*; raises ``Unsure`` on a layout unsafe to edit."""
    titles = google_titles(lines)
    entries: dict[str, ParamDoc] = {}
    insert_at, indent = None, ""
    for n, start in enumerate(titles):
        if lines[start].strip().rstrip(":").strip().lower() not in _GOOGLE_PARAMS:
            continue
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() and not lines[i][0].isspace()),
                   len(lines))
        if n + 1 < len(titles) and titles[n + 1] < end:
            end = titles[n + 1]
        if end == start + 1 and end < len(lines) and not _GOOGLE_TITLE.match(lines[end]):
            raise Unsure
        width = None
        head: tuple[list[str], str] | None = None
        first, body = "", []
        last, starred = start, None
        for i in range(start + 1, end):
            line = lines[i]
            if not line.strip():
                body.append("")
                continue
            depth = len(line) - len(line.lstrip())
            width = depth if width is None else width
            if depth > width and head is not None:
                body.append(line)
                last = i
                continue
            m = _GOOGLE_ENTRY.match(line.strip())
            if depth != width or m is None:
                raise Unsure
            add_entry(entries, head, body, first)
            head, first, body, last = ([m["name"].lstrip("*")], m["type"] or ""), m["text"].strip(), [], i
            if m["name"].startswith("*") and starred is None:
                starred = i
        add_entry(entries, head, body, first)
        if insert_at is None:
            insert_at, indent = (starred if starred is not None else last + 1), " " * (width or 4)
    return Section(entries, insert_at, indent)
