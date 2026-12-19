"""``dev.py docs-i18n``: the docs in every language, with Sphinx's gettext. Settings: ``[tool.devkit.docs_i18n]``
(see ``settings``).

    dev.py docs-i18n update                 # Sphinx's texts -> a .po per page and language (after a docs edit)
    dev.py docs-i18n status                 # how far each language is
    dev.py docs-i18n export de de.json      # untranslated texts for a translator, with a glossary
    dev.py docs-i18n fill de.json           # their translations back (markup checked)
    dev.py docs-i18n check                  # every translation keeps its text's markup
    dev.py docs-i18n build [de ja]          # <out>/<lang>/ for each language, with a language menu
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Annotated, Any

import typer

from .._output import FAILED, OK, flags, say
from ..config import section
from . import catalogs, exchange, site
from .settings import load

__all__ = ["register", "problems"]

#: processes checking languages at once (docutils parses every translation)
CHECK_WORKERS = 8
REQUIRES: tuple[str, ...] = ("sphinx", "babel", "docutils")
EXTERNAL: tuple[str, ...] = ()
Pages = Annotated[list[str] | None, typer.Option("--pages", help="Only pages matching this glob (repeatable).")]


def register(app: typer.Typer, cfg: dict[str, Any]) -> None:
    """Add the ``docs-i18n`` commands, configured by ``[tool.devkit.docs_i18n]`` (``cfg``)."""
    group = typer.Typer(help="The docs in every language (Sphinx gettext).", no_args_is_help=True, add_completion=False,
                        context_settings={"help_option_names": ["-h", "--help"]})

    @group.command()
    @flags
    def update(extract: Annotated[bool, typer.Option("--extract/--no-extract", help="Run Sphinx's gettext first.")] = True,
               ) -> None:
        """Keep every language's .po files in step with the docs."""
        s = load(cfg)
        if extract and catalogs.extract(s):
            raise typer.Exit(FAILED)
        for lang, (total, reused) in catalogs.update(s).items():
            say(f"{lang:6} {total} texts" + (f", {reused} filled from known translations" if reused else ""))

    @group.command()
    @flags
    def status() -> None:
        """Translated / fuzzy / texts per language."""
        for lang, (done, fuzzy, total) in catalogs.status(load(cfg)).items():
            share = 100 * done / total if total else 100
            say(f"{lang:6} {share:5.1f} %  {done} / {total}" + (f"  ({fuzzy} fuzzy)" if fuzzy else ""))

    @group.command()
    @flags
    def export(lang: Annotated[str, typer.Argument(help="Language code.")],
               output: Annotated[Path, typer.Argument(dir_okay=False, help="JSON file to write.")],
               limit: Annotated[int, typer.Option(help="At most this many texts (0: all).")] = 0,
               pages: Pages = None) -> None:
        """Untranslated (and fuzzy) texts of one language as JSON, for a translator."""
        data = exchange.export(load(cfg), lang, limit, only=tuple(pages or ()))
        output.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        say(f"{lang}: {len(data['strings'])} texts -> {output}")

    @group.command()
    @flags
    def fill(source: Annotated[Path, typer.Argument(exists=True, dir_okay=False,
                                                    help="JSON {language: {text: translation}}.")],
             replace: Annotated[bool, typer.Option(help="Also replace translations that exist.")] = False) -> None:
        """Put a translator's JSON into the .po files."""
        data = json.loads(source.read_text(encoding="utf-8"))
        for lang, (filled, refused) in exchange.fill(load(cfg), data, replace).items():
            say(f"{lang}: {filled} filled" + (f", {len(refused)} refused (markup differs)" if refused else ""))
            for text, why in refused:
                say(f"         {text[:70]!r}: {why}")

    @group.command()
    @flags
    def check(clear: Annotated[bool, typer.Option(help="Empty the broken ones (the next export hands them out again).")]
              = False,
              terms: Annotated[bool, typer.Option(help="Also list the project's own texts quoted in other words.")] = False,
              pages: Pages = None) -> None:
        """Every translation keeps its text's reST markup; exits 1 when one does not (and is not cleared)."""
        s, bad = load(cfg), 0
        for lang in s.languages:
            if lang == s.source_language:
                continue
            broken = exchange.broken(s, lang, clear)
            for page, text, why in broken:
                typer.echo(f"{lang} {page}: {text[:60]!r}: {why}")
            bad += len(broken)
            for page, text, ratio in exchange.odd_lengths(s, lang, clear):
                typer.echo(f"{lang} {page}: {text[:60]!r}: {ratio:.2f} times as long, unusual for {lang}")
                bad += 1
            for page, _text, app, words in exchange.off_terms(s, lang, clear, tuple(pages or ())) if terms else []:
                typer.echo(f"{lang} {page}: says {app!r} without the project's {words!r}")
        word = "cleared" if clear else "to look at (broken markup, unusual length)"
        say(f"{bad} translations {word}" if bad else "every translation keeps its markup")
        raise typer.Exit(FAILED if bad and not clear else OK)

    @group.command()
    @flags
    def build(langs: Annotated[list[str] | None, typer.Argument(help="Languages (default: all).")] = None,
              clean: Annotated[bool, typer.Option(help="Rebuild every page.")] = False) -> None:
        """One HTML tree per language, with a language menu."""
        s = load(cfg)
        codes = site.build(s, langs, clean)
        failed = [lang for lang, code in codes.items() if code]
        say(f"{len(codes) - len(failed)} languages built in {s.out}" + (f"; failed: {failed}" if failed else ""))
        raise typer.Exit(FAILED if failed else OK)

    app.add_typer(group, name="docs-i18n")


def problems() -> list[str]:
    """For ``[tool.devkit.check] hooks = ["devkit.docs_i18n:problems"]``: every language's translations that break
    their markup or have an unusual length (nothing is changed; ``dev.py docs-i18n check --clear`` mends them)."""
    cfg = section("docs_i18n") or {}
    s = load(cfg)
    langs = [lang for lang in s.languages if lang != s.source_language]
    with ProcessPoolExecutor(max_workers=min(len(langs), os.cpu_count() or 1, CHECK_WORKERS) or 1) as pool:
        return [line for lines in pool.map(_language_problems, [cfg] * len(langs), langs) for line in lines]


def _language_problems(cfg: dict[str, Any], lang: str) -> list[str]:
    s = load(cfg)
    return ([f"docs {lang} {page}: {why}" for page, _text, why in exchange.broken(s, lang)]
            + [f"docs {lang} {page}: unusual length ({ratio:.2f})" for page, _text, ratio in exchange.odd_lengths(s, lang)])
