"""``[tool.devkit.docs_i18n]``: where the docs and their translations are, which languages, and the project's
hooks. Every key but ``languages`` is optional::

    [tool.devkit.docs_i18n]
    languages = ["de", "ja"]              # or {de = "Deutsch", ...}, or "module:function" giving either
    source = "docs"                       # the Sphinx source folder
    locales = "docs/locales"              # <lang>/LC_MESSAGES/<page>.po (Sphinx's locale_dirs)
    out = "docs/_build/i18n"              # one HTML tree per language: <out>/<lang>/
    source_language = "en"
    skip = ["api/*"]                      # pages (globs) left in the source language
    glossary = "terms.json"               # {lang: {term: translation}}: reviewed wording for translators
    reuse = "module:function"             # {lang: {text: translation}} known elsewhere (the project's catalogues)
    about = "What the project is, for translators."
"""

from __future__ import annotations

import fnmatch
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import ConfigError, root_path, typed
from ..hooks import hook

__all__ = ["Setup", "WHERE", "load"]

WHERE = "tool.devkit.docs_i18n"


@dataclass(frozen=True)
class Setup:
    """The table, checked; paths absolute."""

    source: Path
    locales: Path
    out: Path
    templates: Path                       # Sphinx's gettext output (.pot per page)
    source_language: str
    languages: dict[str, str]             # code -> its name in that language (the switcher's label)
    skip: tuple[str, ...]
    glossary: Path | None
    reuse: Callable[[], dict[str, dict[str, str]]] | None
    about: str

    def skipped(self, page: str) -> bool:
        """Whether ``page`` ("guide/flying") stays in the source language."""
        return any(fnmatch.fnmatch(page, pattern) for pattern in self.skip)

    def po(self, lang: str, page: str) -> Path:
        return self.locales / lang / "LC_MESSAGES" / f"{page}.po"


def load(cfg: dict[str, Any]) -> Setup:
    """The setup from the table ``cfg`` (hooks run here, when a command runs)."""
    source = Path(root_path(typed(cfg, "source", str, "docs", WHERE)))
    glossary = typed(cfg, "glossary", str, "", WHERE)
    reuse = typed(cfg, "reuse", str, "", WHERE)
    return Setup(
        source=source,
        locales=Path(root_path(typed(cfg, "locales", str, "docs/locales", WHERE))),
        out=Path(root_path(typed(cfg, "out", str, "docs/_build/i18n", WHERE))),
        templates=Path(root_path(typed(cfg, "templates", str, "docs/_build/gettext", WHERE))),
        source_language=typed(cfg, "source_language", str, "en", WHERE),
        languages=_languages(cfg.get("languages")),
        skip=tuple(typed(cfg, "skip", list, [], WHERE)),
        glossary=Path(root_path(glossary)) if glossary else None,
        reuse=hook(reuse, WHERE) if reuse else None,
        about=typed(cfg, "about", str, "", WHERE),
    )


def _languages(value: Any) -> dict[str, str]:
    if isinstance(value, str):
        value = hook(value, WHERE)()
    if isinstance(value, list):
        return {str(code): str(code) for code in value}
    if isinstance(value, dict):
        return {str(code): str(name) for code, name in value.items()}
    raise ConfigError(f"[{WHERE}] languages: a list of codes, a table code = name, or 'module:function'")
