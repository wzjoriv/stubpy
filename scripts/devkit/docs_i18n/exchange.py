"""Texts handed to a translator (a person, a service or an AI agent) as JSON and taken back, so nobody edits
.po files by hand:

    export(s, "de", limit=200)   -> {"about", "language", "strings", "where", "glossary"}
    fill(s, {"de": {text: translation}})

``fill`` keeps what is translated (unless ``replace``) and refuses a translation whose reST markup differs from
the source's (``markup.differs``), so a page can never break.
"""

from __future__ import annotations

import fnmatch
import json
import re
import statistics
from pathlib import Path

from .catalogs import messages, pages, read, write
from .markup import differs, repaired, unclosed
from .settings import Setup

__all__ = ["export", "fill", "broken", "off_terms", "odd_lengths"]

#: a translation this many times longer or shorter than the language's usual is suspect (paired with another text)
ODD_LENGTH = 2.5
#: ... judged only on texts at least this long (short ones vary too much)
ODD_LENGTH_MIN_CHARS = 40
#: an app text in capitals this long is a status (shorter: an abbreviation)
STATUS_MIN_CHARS = 4


def export(s: Setup, lang: str, limit: int = 0, fuzzy: bool = True, only: tuple[str, ...] = ()) -> dict:
    """``lang``'s untranslated texts (and fuzzy ones, when ``fuzzy``), at most ``limit`` (0: all), page by page,
    with where each is and the glossary terms they mention. ``only``: pages matching these globs."""
    strings: list[str] = []
    where: dict[str, list[str]] = {}
    for page, _path, msg in messages(s, lang):
        if msg.string and not (fuzzy and msg.fuzzy) or only and not any(fnmatch.fnmatch(page, g) for g in only):
            continue
        if msg.id not in where:
            strings.append(msg.id)
            where[msg.id] = []
        if page not in where[msg.id]:
            where[msg.id].append(page)
        if limit and len(strings) >= limit:
            break
    shown = {part.strip(" .,:;") for x in strings for m in _SHOWN.findall(x) for part in m.split("›")}
    used = {t: w for t, w in _known_terms(s, lang).items()                  # the project's own words, as written
            if t[:1].isupper() and (t in shown if " " not in t and not _status(t)
                                    else any(re.search(_whole(t), x) for x in strings))}
    used.update({t: w for t, w in _glossary(s).get(lang, {}).items()       # the reviewed wording wins
                 if any(re.search(_whole(t), x, re.IGNORECASE) for x in strings)})
    return {"about": s.about, "language": lang, "name": s.languages.get(lang, lang), "strings": strings,
            "where": where, "glossary": used}


#: italic text (menu items, buttons as the docs show them): a one-word app text counts only there ("Edit" the menu,
#: not "edit" in a sentence)
_SHOWN = re.compile(r"(?<!\*)\*([^*\s][^*]*)\*(?!\*)")


def _status(text: str) -> bool:
    """A project text in capitals (PAUSED, EDIT, CLICK MAP TO SET NEW GOAL): a status the program shows, translated
    wherever the docs quote it. Abbreviations (GPU, OK, URL) are shorter."""
    return len(text) >= STATUS_MIN_CHARS and text.isupper()


def _whole(term: str) -> str:
    """A pattern for ``term`` as a whole (not inside a longer word), whatever its first and last characters."""
    return rf"(?<!\w){re.escape(term)}(?!\w)"


def _known_terms(s: Setup, lang: str) -> dict[str, str]:
    """What the ``reuse`` hook already translates (names of menus, panels, buttons; lines the program shows)."""
    if s.reuse is None:
        return {}
    return {text: words for text, words in s.reuse().get(lang, {}).items() if text and "{" not in text}


def _glossary(s: Setup) -> dict[str, dict[str, str]]:
    if s.glossary is None or not s.glossary.exists():
        return {}
    with open(s.glossary, encoding="utf-8") as fh:
        return json.load(fh)


def fill(s: Setup, data: dict[str, dict[str, str]], replace: bool = False) -> dict[str, tuple[int, list[tuple[str, str]]]]:
    """Put ``data`` ({lang: {text: translation}}) into the .po files. Per language: (filled, [(text, why refused)])."""
    out: dict[str, tuple[int, list[tuple[str, str]]]] = {}
    for lang, translations in sorted(data.items()):
        filled, refused = 0, []
        seen: set[str] = set()
        paths: dict[Path, None] = {}
        for _page, path, msg in messages(s, lang):
            if msg.id in translations:
                paths[path] = None
        for path in paths:
            catalog = read(path, lang)
            changed = False
            for msg in catalog:
                new = translations.get(msg.id) if isinstance(msg.id, str) else None
                if not new or msg.string and not msg.fuzzy and not replace:
                    continue
                new = repaired(new) if "`" in new or "*" in new else new
                why = differs(msg.id, new) or _unclosed_why(msg.id, new)
                if why:
                    if msg.id not in seen:
                        refused.append((msg.id, why))
                        seen.add(msg.id)
                    continue
                msg.string, changed = new, True
                msg.flags.discard("fuzzy")
                filled += 1
            if changed:
                write(path, catalog)
        out[lang] = (filled, refused)
    return out


def _unclosed_why(source: str, translation: str) -> str:
    """Why ``translation``'s inline markup does not work where ``source``'s does ("" when it works)."""
    if "`" not in translation and "*" not in translation:
        return ""
    return "inline markup does not close (touches a letter)" if unclosed(translation) > unclosed(source) else ""


def broken(s: Setup, lang: str, clear: bool = False) -> list[tuple[str, str, str]]:
    """``lang``'s translations that break their text's markup: (page, text, why); with ``clear`` the ones the
    escaped-space repair fixes are repaired, the others emptied (export hands them out again)."""
    found: list[tuple[str, str, str]] = []
    for page in pages(s):
        if not s.po(lang, page).exists():
            continue
        path = s.po(lang, page)
        catalog, changed = read(path, lang), False
        for msg in catalog:
            if not isinstance(msg.id, str) or not msg.string:
                continue
            why = differs(msg.id, msg.string) or _unclosed_why(msg.id, msg.string)
            if why:
                fixed = repaired(msg.string)
                mended = not differs(msg.id, fixed) and not _unclosed_why(msg.id, fixed)
                found.append((page, msg.id, why + (" (repaired)" if mended and clear else "")))
                if clear:
                    msg.string, changed = fixed if mended else "", True
        if changed:
            write(path, catalog)
    return found


def off_terms(s: Setup, lang: str, clear: bool = False, only: tuple[str, ...] = ()) -> list[tuple[str, str, str, str]]:
    """Translations quoting one of the project's own texts (two words or more) without the project's translation of it:
    (page, text, the project's text, its translation); emptied when ``clear`` (export hands them out again, with the
    project's words in the glossary). ``only``: pages matching these globs."""
    known = {t: w for t, w in _known_terms(s, lang).items() if t[:1].isupper() and (len(t.split()) >= 2 or _status(t))}
    found = []
    for page in pages(s):
        path = s.po(lang, page)
        if only and not any(fnmatch.fnmatch(page, g) for g in only) or not path.exists():
            continue
        catalog, changed = read(path, lang), False
        for msg in catalog:
            if not isinstance(msg.id, str) or not msg.string or msg.fuzzy:
                continue
            quoted = [t for t in known if t in msg.id and re.search(_whole(t), msg.id)]
            quoted = [t for t in quoted if not any(t != u and t in u for u in quoted)]    # the longest text quoted
            said = msg.string.casefold()                                                # a capital may move
            off = [(t, known[t]) for t in quoted if known[t].casefold() not in said]
            found += [(page, msg.id, t, w) for t, w in off]
            if off and clear:
                msg.string, changed = "", True
        if changed:
            write(path, catalog)
    return found


def odd_lengths(s: Setup, lang: str, clear: bool = False) -> list[tuple[str, str, float]]:
    """Translations whose length is far from the language's usual (ODD_LENGTH times its median ratio): likely a
    translation of another text, or cut short. (page, text, ratio); emptied when ``clear``."""
    app = s.reuse().get(lang, {}) if s.reuse else {}                        # the project's own wording is trusted
    rows = [(page, msg.id, len(msg.string) / len(msg.id)) for page, _path, msg in messages(s, lang)
            if msg.string and len(msg.id) >= ODD_LENGTH_MIN_CHARS and app.get(msg.id) != msg.string]
    if not rows:
        return []
    usual = statistics.median(r for _p, _t, r in rows)
    odd = [(p, t, r) for p, t, r in rows if r > usual * ODD_LENGTH or r < usual / ODD_LENGTH]
    if clear:
        wrong = {t for _p, t, _r in odd}
        for page in {p for p, _t, _r in odd}:
            path = s.po(lang, page)
            catalog = read(path, lang)
            for msg in catalog:
                if msg.id in wrong:
                    msg.string = ""
            write(path, catalog)
    return odd
