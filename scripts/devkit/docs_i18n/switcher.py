"""Sphinx extension: a language menu on every page, and right-to-left pages for a right-to-left language.

In conf.py (``scripts`` on ``sys.path``): ``extensions += ["devkit.docs_i18n.switcher"]``. A plain build has no
``docs_i18n_languages`` and shows no menu; ``dev.py docs-i18n build`` sets it to ``{"en": "English", ...}``.
The menu goes to the same page in the chosen language (``../<lang>/<page>`` from the tree's root).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from babel import Locale
from babel.core import UnknownLocaleError

__all__ = ["setup"]

STATIC = Path(__file__).with_name("static")
#: the menu's files, copied into each built tree's _static
FILES = ("docs_i18n.js", "docs_i18n.css")


def _right_to_left(lang: str | None) -> bool:
    try:
        return bool(lang) and Locale.parse(lang).text_direction == "rtl"
    except (UnknownLocaleError, ValueError):
        return False


def _add(app, _config) -> None:
    menu = app.config.docs_i18n_languages
    if not menu:
        return
    langs = json.loads(menu) if isinstance(menu, str) else dict(menu)
    app.connect("build-finished", _copy_files)
    app.add_css_file("docs_i18n.css")
    app.add_js_file("docs_i18n.js", **{"data-languages": json.dumps(langs, ensure_ascii=False),
                                       "data-current": app.config.language or "",
                                       "data-rtl": "1" if _right_to_left(app.config.language) else ""})


def _copy_files(app, error) -> None:
    """The menu's script and style into ``_static`` after every build (Sphinx skips its static copy when no page
    changed, so a changed script would stay old)."""
    if error is None and app.builder.format == "html":
        target = Path(app.outdir) / "_static"
        target.mkdir(parents=True, exist_ok=True)
        for name in FILES:
            shutil.copyfile(STATIC / name, target / name)


def setup(app):
    app.add_config_value("docs_i18n_languages", "", "html")
    app.connect("config-inited", _add)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
