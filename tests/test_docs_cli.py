"""The command-line reference page lists exactly the options ``stubpy generate`` has."""

import re
from pathlib import Path

from stubpy.cli.parser import build_parser

CLI_PAGE = Path(__file__).resolve().parents[1] / "docs" / "reference" / "cli.rst"


def _generate_options() -> set[str]:
    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    gen = sub.choices["generate"]
    return {o.split("=")[0] for a in gen._actions for o in a.option_strings if o.startswith("--") and o != "--help"}


def _table_options() -> set[str]:
    text = CLI_PAGE.read_text(encoding="utf-8")
    table = text.split("\nOptions\n-------\n", 1)[1].split("\n``docstrings`` options\n", 1)[0]
    return set(re.findall(r"``(--[a-z][a-z-]*)", table))


def test_every_generate_option_is_documented():
    missing = _generate_options() - set(re.findall(r"--[a-z][a-z-]*", CLI_PAGE.read_text(encoding="utf-8")))
    assert not missing, f"options missing from {CLI_PAGE.name}: {sorted(missing)}"


def test_every_documented_option_exists():
    unknown = _table_options() - _generate_options()
    assert not unknown, f"options in {CLI_PAGE.name} that 'stubpy generate' lacks: {sorted(unknown)}"
