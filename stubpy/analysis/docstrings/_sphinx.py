"""
Sphinx / reST field-list docstring parsing.
"""
from __future__ import annotations

import re

from ._clean import clean_type
from ._scan import Section, Unsure, trim
from .models import DocstringTypes, ParamDoc

_RST_PARAM_TYPED = re.compile(r"^\s*:param\s+(?P<type>\S+)\s+(?P<name>\w+)\s*:")
_RST_PARAM_NAME = re.compile(r"^\s*:param\s+(?P<name>\w+)\s*:")
_RST_TYPE = re.compile(r"^\s*:type\s+(?P<name>\w+)\s*:\s*(?P<type>.+)")
_RST_RTYPE = re.compile(r"^\s*:rtype\s*:\s*(?P<type>.+)")


def parse_sphinx(doc: str) -> DocstringTypes:
    """Parse ``:param type name:``, ``:type name:`` and ``:rtype:`` fields."""
    result = DocstringTypes()
    type_overrides: dict[str, str] = {}

    for line in doc.splitlines():
        m = _RST_PARAM_TYPED.match(line)
        if m:
            pname = m.group("name").strip()
            ptype = clean_type(m.group("type").strip())
            if pname and ptype:
                result.params.setdefault(pname, ptype)
            continue

        m = _RST_PARAM_NAME.match(line)
        if m:
            pname = m.group("name").strip()
            if pname:
                result.params.setdefault(pname, "")
            continue

        m = _RST_TYPE.match(line)
        if m:
            pname = m.group("name").strip()
            ptype = clean_type(m.group("type").strip())
            if pname and ptype:
                type_overrides[pname] = ptype
            continue

        m = _RST_RTYPE.match(line)
        if m:
            ptype = clean_type(m.group("type").strip())
            if ptype and result.returns is None:
                result.returns = ptype
            continue

    for pname, ptype in type_overrides.items():
        result.params[pname] = ptype

    result.params = {k: v for k, v in result.params.items() if v}
    return result


_SPHINX_FIELD = re.compile(r"^:(?P<kind>[A-Za-z]+)(?:\s+(?P<arg>[^:]*?))?\s*:(?P<text>.*)$")

_SPHINX_KINDS = frozenset({"param", "parameter", "arg", "argument", "key", "keyword", "type", "returns", "return",
                           "rtype", "raises", "raise", "except", "yields", "yield", "ytype", "var", "ivar", "cvar",
                           "vartype", "meta"})


def sphinx_fields(lines: list[str]) -> list[int]:
    """The lines opening a known field (``:param x:``, ``:rtype:``, ...)."""
    return [i for i, line in enumerate(lines)
            if (m := _SPHINX_FIELD.match(line)) and m["kind"].lower() in _SPHINX_KINDS]


def scan_sphinx(lines: list[str]) -> Section:
    """The parameter entries of the ``:param:`` and ``:type:`` fields of *lines*; raises ``Unsure`` on a layout unsafe to edit."""
    entries: dict[str, ParamDoc] = {}
    types: dict[str, str] = {}
    insert_at = starred = None
    i = 0
    while i < len(lines):
        m = _SPHINX_FIELD.match(lines[i])
        if m is None or m["kind"].lower() not in _SPHINX_KINDS:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and lines[j].strip() and lines[j][0].isspace():
            j += 1
        kind, arg = m["kind"].lower(), (m["arg"] or "").split()
        if kind in ("param", "parameter", "arg", "argument", "key", "keyword"):
            if not arg or len(arg) > 2 and kind != "param":
                raise Unsure
            name = arg[-1].lstrip("*")
            entries.setdefault(name, ParamDoc(name, " ".join(arg[:-1]), (m["text"].strip(), *trim(lines[i + 1:j]))))
            if arg[-1].startswith("*"):
                starred = i if starred is None else starred
            else:
                insert_at = j
        elif kind == "type" and len(arg) == 1:
            types[arg[0].lstrip("*")] = " ".join([m["text"].strip(), *(s.strip() for s in lines[i + 1:j])])
            if not arg[0].startswith("*"):
                insert_at = j
        i = j
    for name, text in types.items():
        if name in entries:
            entries[name] = ParamDoc(name, text, entries[name].description)
    if starred is not None and (insert_at is None or starred < insert_at):
        insert_at = starred
    return Section(entries, insert_at)
