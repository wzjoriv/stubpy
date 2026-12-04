"""The translation catalogues: Sphinx's .pot per page (``extract``), one .po per page and language kept in
step with them (``update``), and how far each language is (``status``)."""

from __future__ import annotations

import io
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

from babel.core import UnknownLocaleError
from babel.messages.catalog import Catalog, Message
from babel.messages.pofile import read_po, write_po

from ..paths import ROOT
from .settings import Setup

__all__ = ["extract", "pages", "update", "messages", "status", "read", "write"]


def extract(s: Setup) -> int:
    """Sphinx's gettext builder: a .pot per page under ``s.templates``. Its exit code."""
    return subprocess.call([sys.executable, "-m", "sphinx", "-b", "gettext", "-q", "-D", "gettext_compact=0",
                            str(s.source), str(s.templates)], cwd=ROOT)


def pages(s: Setup) -> dict[str, Path]:
    """Page ("guide/flying") -> its .pot, skipped pages left out."""
    found = {p.relative_to(s.templates).with_suffix("").as_posix(): p for p in sorted(s.templates.rglob("*.pot"))}
    return {page: path for page, path in found.items() if not s.skipped(page)}


def read(path: Path, lang: str | None = None) -> Catalog:
    with open(path, "rb") as fh:
        try:
            return read_po(fh, locale=lang)
        except UnknownLocaleError:
            fh.seek(0)
            return read_po(fh)


def write(path: Path, catalog: Catalog) -> None:
    """Save ``catalog`` unless only its dates would change (line numbers left out too), so a docs edit
    rewrites only the files of the pages it touched."""
    buffer = io.BytesIO()
    write_po(buffer, catalog, width=0, include_lineno=False)
    new = buffer.getvalue()
    if path.exists() and _DATES.sub(b"", path.read_bytes()) == _DATES.sub(b"", new):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(new)


#: The header lines that change on every run
_DATES = re.compile(rb'^"(POT-Creation-Date|PO-Revision-Date): [^"]*"$', re.MULTILINE)


def update(s: Setup) -> dict[str, tuple[int, int]]:
    """Every language's .po files in step with the .pot files: new texts added (filled from the ``reuse`` hook
    when it knows them), changed ones marked fuzzy, gone ones and gone pages dropped. Per language:
    (texts, texts filled from ``reuse``)."""
    known = s.reuse() if s.reuse else {}
    templates = pages(s)
    result: dict[str, tuple[int, int]] = {}
    for lang in s.languages:
        if lang == s.source_language:
            continue
        total = reused = 0
        theirs = known.get(lang, {})
        for page, template in templates.items():                 # read per language: update() shares messages
            path = s.po(lang, page)
            catalog = read(path, lang) if path.exists() else _new(lang)
            catalog.update(read(template), no_fuzzy_matching=False)
            catalog.obsolete.clear()
            for msg in catalog:
                if msg.id and not msg.string and isinstance(msg.id, str) and msg.id in theirs:
                    msg.string, reused = theirs[msg.id], reused + 1
                total += bool(msg.id)
            write(path, catalog)
        for stale in _stale(s, lang, set(templates)):
            stale.unlink()
        result[lang] = (total, reused)
    return result


def _new(lang: str) -> Catalog:
    try:
        return Catalog(locale=lang)
    except UnknownLocaleError:
        return Catalog()


def _stale(s: Setup, lang: str, current: set[str]) -> list[Path]:
    folder = s.locales / lang / "LC_MESSAGES"
    if not folder.is_dir():
        return []
    return [p for p in folder.rglob("*.po") if p.relative_to(folder).with_suffix("").as_posix() not in current]


def messages(s: Setup, lang: str) -> Iterator[tuple[str, Path, Message]]:
    """(page, its .po, message) of every text of ``lang``'s pages."""
    for page in pages(s):
        path = s.po(lang, page)
        if path.exists():
            for msg in read(path, lang):
                if msg.id and isinstance(msg.id, str):
                    yield page, path, msg


def status(s: Setup) -> dict[str, tuple[int, int, int]]:
    """Per language: (translated, fuzzy, texts)."""
    out: dict[str, tuple[int, int, int]] = {}
    for lang in s.languages:
        if lang == s.source_language:
            continue
        done = fuzzy = total = 0
        for _page, _path, msg in messages(s, lang):
            total += 1
            fuzzy += bool(msg.string) and msg.fuzzy
            done += bool(msg.string) and not msg.fuzzy
        out[lang] = (done, fuzzy, total)
    return out
