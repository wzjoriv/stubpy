"""
Sphinx extension: the ``tutorial/`` folder as the site's Tutorial section.

The tutorial READMEs stay the source of truth. When the build starts, each one is copied to ``docs/tutorial/``
(git-ignored) as an ``index.md`` for MyST, with its pictures. Links between lessons and chapters become page
links, links to other files point at the repository, and a lesson page links its script and notebook. A file is
rewritten only when its content changes, so unchanged lessons are not read again. A link whose target is
missing is reported as a warning.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

try:
    from sphinx.util import logging
except ImportError:
    import logging

ROOT = Path(__file__).resolve().parents[2]


def _repository() -> str:
    """The ``Repository`` URL of ``[project.urls]`` in the project's ``pyproject.toml``."""
    found = re.search(r'(?m)^Repository\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    if found is None:
        raise RuntimeError("pyproject.toml has no [project.urls] Repository")
    return found[1].rstrip("/")


SOURCE = ROOT / "tutorial"
TARGET = "tutorial"
REPO = _repository()
BRANCH = "main"
OVERVIEW_TITLE = "Course overview"
PICTURE = re.compile(r'<p align="center">\s*<img src="([^"]+)" alt="([^"]*)"(?: width="(\d+)")?\s*/?>\s*</p>')
LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
HEADING = re.compile(r"(?m)^# (.+)$")
NUMBER = re.compile(r"^(\d+)_")
LOGGER = logging.getLogger(__name__)
SKIP = {"__pycache__", ".ipynb_checkpoints", "outputs"}


def _github(path: Path) -> str:
    """The repository URL of *path*: a folder's tree or a file's blob."""
    kind = "tree" if path.is_dir() else "blob"
    return f"{REPO}/{kind}/{BRANCH}/{path.relative_to(ROOT).as_posix()}"


def _link(match: re.Match[str], folder: Path) -> str:
    text, target = match[1], match[2]
    if re.match(r"^[a-z]+:|^#", target):
        return match[0]
    path_part, _, anchor = target.partition("#")
    path = (folder / path_part).resolve()
    suffix = f"#{anchor}" if anchor else ""
    if path.is_dir() and (path / "README.md").exists() and path.is_relative_to(SOURCE):
        page = Path(os.path.relpath(path, folder)) / "index.md"
        return f"[{text}]({page.as_posix()}{suffix})"
    if path.exists():
        return f"[{text}]({_github(path)}{suffix})"
    LOGGER.warning("tutorial link to a missing file: %s in %s", target, folder / "README.md")
    return text


def _picture(match: re.Match[str]) -> str:
    src, alt, width = match[1], match[2], match[3]
    lines = [f"```{{image}} {src}", f":alt: {alt}"]
    if width:
        lines.append(f":width: {width}px")
    return "\n".join([*lines, ":align: center", "```"])


def _number(folder: Path) -> str:
    """``"1.2"`` for ``01_basics/02_profiles``, ``"1"`` for ``01_basics``."""
    parts = [NUMBER.match(part) for part in folder.relative_to(SOURCE).parts]
    return ".".join(str(int(found[1])) for found in parts if found)


def _files_line(folder: Path) -> str:
    """Links to a lesson's script and notebook in the repository."""
    files = sorted((path for path in folder.iterdir() if path.suffix in (".py", ".ipynb")), key=lambda path: path.suffix != ".py")
    if not files:
        return ""
    links = " · ".join(f"[`{path.name}`]({_github(path)})" for path in files)
    return f"\n**Files:** {links} · [the lesson folder]({_github(folder)})\n"


def page(folder: Path) -> str:
    """The site page of the README in *folder*."""
    text = (folder / "README.md").read_text(encoding="utf-8")
    text = PICTURE.sub(_picture, text)
    text = LINK.sub(lambda match: _link(match, folder), text)
    if folder == SOURCE:
        text = HEADING.sub(f"# {OVERVIEW_TITLE}", text, count=1)
    elif folder.parent != SOURCE:
        text = HEADING.sub(lambda found: f"# {_number(folder)} {found[1]}", text, count=1)
        head, _, rest = text.partition("\n")
        text = f"{head}\n{_files_line(folder)}{rest}"
    children = sorted(path for path in folder.iterdir() if path.is_dir() and (path / "README.md").exists())
    if children and folder != SOURCE:
        entries = "\n".join(f"{child.name}/index" for child in children)
        text = text.rstrip() + f"\n\n```{{toctree}}\n:hidden:\n:maxdepth: 1\n\n{entries}\n```\n"
    return text


def _write(path: Path, data: bytes) -> None:
    if not path.exists() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def generate(out: Path) -> list[Path]:
    """Write the tutorial pages and their pictures under *out*; remove pages whose lesson is gone."""
    written: list[Path] = []
    for readme in sorted(SOURCE.rglob("README.md")):
        folder = readme.parent
        if SKIP & set(folder.relative_to(SOURCE).parts):
            continue
        target = out / folder.relative_to(SOURCE)
        _write(target / "index.md", page(folder).encode("utf-8"))
        written.append(target / "index.md")
        pictures = folder / "outputs"
        if pictures.is_dir():
            for picture in pictures.iterdir():
                if picture.is_file():
                    _write(target / "outputs" / picture.name, picture.read_bytes())
                    written.append(target / "outputs" / picture.name)
    keep = set(written)
    for stale in [path for path in out.rglob("*") if path.is_file() and path not in keep]:
        stale.unlink()
    for empty in sorted((path for path in out.rglob("*") if path.is_dir()), reverse=True):
        if not any(empty.iterdir()):
            shutil.rmtree(empty)
    return written


def _build(app: Any) -> None:
    generate(Path(app.srcdir) / TARGET)


def setup(app: Any) -> dict[str, Any]:
    app.connect("builder-inited", _build)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
