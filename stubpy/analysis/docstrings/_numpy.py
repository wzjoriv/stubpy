"""
NumPy-style docstring parsing.
"""
from __future__ import annotations

import re

from ._clean import clean_type
from ._scan import Section, Unsure, add_entry
from .models import DocstringTypes, ParamDoc

_NUMPY_DASHES = re.compile(r"^\s*-{3,}\s*$")

_NUMPY_PARAM_LINE = re.compile(
    r"^(?P<name>\*{0,2}\w+(?:\s*,\s*\*{0,2}\w+)*)\s*:\s*(?P<type>.+?)\s*$"
)

_DEFAULT_SUFFIX = re.compile(r"(?:\s*,\s*(?:optional|default\b.*|defaults\b.*))+$", re.IGNORECASE)

_PARAM_SECTIONS = (
    "parameters", "params", "other parameters",
    "keyword args", "keyword arguments",
)


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    """Split *lines* into sections keyed by lower-cased title (a title is underlined by dashes)."""
    sections: dict[str, list[str]] = {}
    current_title: str | None = None
    current_body: list[str] = []
    i = 0
    while i < len(lines):
        if i + 1 < len(lines) and _NUMPY_DASHES.match(lines[i + 1]):
            if current_title is not None:
                sections[current_title.lower()] = current_body
            current_title = lines[i].strip()
            current_body = []
            i += 2
            continue
        if current_title is not None:
            current_body.append(lines[i])
        i += 1
    if current_title is not None:
        sections[current_title.lower()] = current_body
    return sections


def parse_numpy(doc: str) -> DocstringTypes:
    """Parse parameter and return types from a NumPy-style docstring."""
    result = DocstringTypes()
    sections = _split_sections(doc.expandtabs(4).splitlines())

    for section_name in _PARAM_SECTIONS:
        for line in sections.get(section_name, []):
            if line[:1].isspace():
                continue
            m = _NUMPY_PARAM_LINE.match(line.strip())
            if m:
                ptype = clean_type(_DEFAULT_SUFFIX.sub("", m.group("type").strip()))
                for pname in (n.strip().lstrip("*") for n in m.group("name").split(",")):
                    if pname and ptype and pname not in result.params:
                        result.params[pname] = ptype

    for section_name in ("returns", "return", "yields", "yield"):
        for line in sections.get(section_name, []):
            stripped = line.strip()
            if not stripped:
                continue
            ptype = clean_type(stripped.split(" : ", 1)[1] if " : " in stripped else stripped)
            if ptype and result.returns is None:
                result.returns = f"Iterator[{ptype}]" if section_name.startswith("yield") else ptype
            break

    return result


_DASHES = re.compile(r"^-{3,}\s*$")

_NUMPY_ENTRY = re.compile(r"^(?P<names>\*{0,2}\w+(?:\s*,\s*\*{0,2}\w+)*)\s*(?::\s*(?P<type>.*?))?\s*$")

_NUMPY_PARAMS = ("parameters", "params", "other parameters")


def numpy_titles(lines: list[str]) -> list[int]:
    """The lines holding a section title underlined by dashes."""
    return [i for i in range(len(lines) - 1)
            if lines[i].strip() and not lines[i][0].isspace() and _DASHES.match(lines[i + 1])]


def scan_numpy(lines: list[str]) -> Section:
    """The parameter entries of the ``Parameters`` sections of *lines*; raises ``Unsure`` on a layout unsafe to edit."""
    titles = numpy_titles(lines)
    entries: dict[str, ParamDoc] = {}
    insert_at = None
    for n, start in enumerate(titles):
        if lines[start].strip().lower() not in _NUMPY_PARAMS:
            continue
        end = titles[n + 1] if n + 1 < len(titles) else len(lines)
        end = next((i for i in range(start + 3, end) if lines[i].startswith(">>>") and not lines[i - 1].strip()), end)
        head: tuple[list[str], str] | None = None
        body: list[str] = []
        last, starred = start + 1, None
        for i in range(start + 2, end):
            line = lines[i]
            if not line.strip():
                body.append("")
                continue
            if line[0].isspace():
                if head is None:
                    raise Unsure
                body.append(line)
                last = i
                continue
            m = _NUMPY_ENTRY.match(line)
            if m is None:
                raise Unsure
            add_entry(entries, head, body)
            head, body, last = ([n.strip().lstrip("*") for n in m["names"].split(",")], m["type"] or ""), [], i
            if m["names"].startswith("*") and starred is None:
                starred = i
        add_entry(entries, head, body)
        if insert_at is None:
            insert_at = starred if starred is not None else last + 1
    return Section(entries, insert_at)
