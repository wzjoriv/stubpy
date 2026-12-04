"""One HTML tree per language (``<out>/<lang>/``) with a language switcher, and ``<out>/index.html`` opening the
language chosen in the menu before, else the built one closest to the browser's languages, else the source's.

The switcher is the Sphinx extension ``devkit.docs_i18n.switcher`` (list it in conf.py's ``extensions``): it
does nothing in a plain build and shows a language menu when built here (``docs_i18n_languages`` set).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from ..paths import ROOT
from .settings import Setup

__all__ = ["build", "start_page"]

#: ``<out>/index.html``: picks the language (__BUILT__, __SOURCE__ filled in)
START = Path(__file__).with_name("static") / "start.html"


def build(s: Setup, langs: list[str] | None = None, clean: bool = False) -> dict[str, int]:
    """Build ``langs`` (default: every language, the source one included). Per language: Sphinx's exit code."""
    chosen = langs or [s.source_language, *(x for x in s.languages if x != s.source_language)]
    menu = json.dumps({code: s.languages.get(code, code) for code in [s.source_language, *s.languages]},
                      ensure_ascii=False, separators=(",", ":"))
    codes: dict[str, int] = {}
    for lang in chosen:
        target = s.out / lang
        args = [sys.executable, "-m", "sphinx", "-b", "html", "-q", "-D", f"language={lang}",
                "-D", f"docs_i18n_languages={menu}", "-d", str(s.out / ".doctrees" / lang)]
        if lang != s.source_language:
            args += ["-D", f"locale_dirs={_relative(s.locales, s.source)}", "-D", "gettext_compact=0"]
        if clean:
            args.append("-E")
        codes[lang] = subprocess.call([*args, str(s.source), str(target)], cwd=ROOT)
    s.out.mkdir(parents=True, exist_ok=True)
    (s.out / "index.html").write_text(start_page(s), encoding="utf-8")
    return codes


def start_page(s: Setup) -> str:
    """``<out>/index.html`` for the languages built there (a folder with its index.html)."""
    built = sorted(p.parent.name for p in s.out.glob("*/index.html"))
    return (START.read_text(encoding="utf-8").replace("__BUILT__", json.dumps(built))
            .replace("__SOURCE__", s.source_language))


def _relative(path: Path, start: Path) -> str:
    try:
        return path.relative_to(start).as_posix()
    except ValueError:
        return str(path)
