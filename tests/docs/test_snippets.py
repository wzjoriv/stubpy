"""Every ``$ stubpy ...`` command the docs show parses with the real command line."""
import re
import shlex
from pathlib import Path

import pytest

from stubpy.cli.parser import build_parser, with_default_command

DOCS = Path(__file__).resolve().parents[2] / "docs"
_COMMAND = re.compile(r"^\s*\$ (?:python -m )?stubpy(?: (.*))?$")


def _commands() -> list[tuple[str, str]]:
    found = []
    for page in sorted(DOCS.rglob("*.rst")):
        if "_build" in page.parts:
            continue
        for line in page.read_text(encoding="utf-8").splitlines():
            if m := _COMMAND.match(line):
                command = (m.group(1) or "").split(" #")[0].split(" &&")[0].strip()
                found.append((f"{page.relative_to(DOCS).as_posix()}: {line.strip()}", command))
    return found


COMMANDS = _commands()


def test_the_docs_show_commands():
    assert len(COMMANDS) > 20


@pytest.mark.parametrize(("where", "command"), COMMANDS, ids=[w for w, _ in COMMANDS])
def test_a_documented_command_parses(where, command):
    argv = shlex.split(command, posix=True)
    if argv in ([], ["--version"], ["--help"], ["-h"]):
        return
    try:
        build_parser().parse_args(with_default_command(argv))
    except SystemExit as exc:
        pytest.fail(f"{where} does not parse (exit {exc.code})")
