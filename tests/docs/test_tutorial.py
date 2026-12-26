"""The lessons in ``tutorial/`` run, print what their READMEs show, and link up in course order."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TUTORIAL = ROOT / "tutorial"
SCRIPTS = sorted(TUTORIAL.glob("[0-9][0-9]_*/[0-9][0-9]_*/*.py"))
CHAPTERS = sorted(path for path in TUTORIAL.glob("[0-9][0-9]_*") if path.is_dir())
LESSON_FILES = {"README.md", "assets", "outputs"}
TEXT_BLOCK = re.compile(r"^```text\n(.*?)^```$", re.M | re.S)
TRIMMED = re.compile(r"\n\.\.\. \(\d+ more lines\)$")
NO_PROCESSES = sys.platform in ("emscripten", "wasi")

sys.path.insert(0, str(ROOT / "scripts"))

from devkit.tutorial_pages import course  # noqa: E402

tutorial_pages = course(ROOT / "docs")


def _run(script: Path, cwd: Path) -> str:
    """Run *script* from a copy of its lesson folder and return what it printed."""
    if (script.parent / "assets").is_dir():
        shutil.copytree(script.parent / "assets", cwd / "assets")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(ROOT), os.environ.get("PYTHONPATH", "")])),
           "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, str(script)], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_course_has_every_chapter_and_lesson():
    assert len(CHAPTERS) == 5
    assert len(SCRIPTS) >= 19
    assert [path.parent for path in SCRIPTS] == sorted(path.parent for path in TUTORIAL.glob("*/*/README.md"))


@pytest.mark.skipif(NO_PROCESSES, reason="needs subprocesses")
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda path: path.parent.name)
def test_lesson_prints_what_its_readme_shows(script, tmp_path):
    printed = _run(script, tmp_path).replace("\r\n", "\n")
    shown = TEXT_BLOCK.findall((script.parent / "README.md").read_text(encoding="utf-8"))
    assert shown, script.name
    for block in shown:
        assert TRIMMED.sub("", block.rstrip("\n")) in printed, (script.name, block)


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda path: path.parent.name)
def test_lesson_folder_holds_only_the_lesson(script):
    extra = {path.name for path in script.parent.iterdir()} - LESSON_FILES - {script.name, f"{script.stem}.ipynb"}
    assert not extra, (script.parent.name, extra)
    assert script.with_suffix(".ipynb").is_file()


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda path: path.parent.name)
def test_lesson_starts_with_a_title(script):
    text = script.read_text(encoding="utf-8")
    assert text.startswith('"""\n# '), script.name
    assert "\r" not in text


def test_next_links_follow_lesson_order():
    for script, following in zip(SCRIPTS, [*SCRIPTS[1:], None], strict=True):
        found = re.findall(r"^Next: \[[^\]]*\]\(([^)]+)\)$", (script.parent / "README.md").read_text(encoding="utf-8"),
                           re.M)
        expected = [following.parent.resolve()] if following else []
        assert [(script.parent / link).resolve() for link in found] == expected, script.parent.name


def test_course_readme_lists_every_chapter_and_chapter_readmes_every_lesson():
    course = (TUTORIAL / "README.md").read_text(encoding="utf-8")
    assert re.findall(r"^\d\. \[[^\]]+\]\((\d\d_[a-z_]+)/\)", course, re.M) == [path.name for path in CHAPTERS]
    for number, chapter in enumerate(CHAPTERS, 1):
        text = (chapter / "README.md").read_text(encoding="utf-8")
        lessons = sorted(path.name for path in chapter.iterdir() if path.is_dir())
        rows = re.findall(rf"^- \[{number}\.(\d) [^\]]+\]\((\d\d_[a-z_]+)/\)", text, re.M)
        assert [folder for _, folder in rows] == lessons, chapter.name
        assert [int(index) for index, _ in rows] == list(range(1, len(lessons) + 1)), chapter.name


def test_docs_page_lists_every_chapter():
    table = (ROOT / "docs" / "start" / "tutorial.rst").read_text(encoding="utf-8")
    assert re.findall(r":doc:`\.\./tutorial/(\d\d_[a-z_]+)/index`", table) == [path.name for path in CHAPTERS]


def test_tutorial_pages_have_no_folder_links():
    folders = {TUTORIAL, *CHAPTERS, *(path.parent for path in SCRIPTS)}
    for folder in folders:
        text = tutorial_pages.page(folder)
        assert "<img" not in text, folder
        assert not re.findall(r"\]\((?!https?:)[^)\s]*(?:/|README\.md)\)", text), folder


def test_tutorial_pages_are_stable(tmp_path):
    first = {path: path.read_bytes() for path in tutorial_pages.generate(tmp_path)}
    second = tutorial_pages.generate(tmp_path)
    assert set(second) == set(first)
    assert all(path.read_bytes() == first[path] for path in second)
