"""
Sphinx extension: the ``tutorial/`` folder as the site's Tutorial section.

The tutorial READMEs stay the source of truth. When the build starts, each one is copied to ``docs/tutorial/``
(git-ignore it) as an ``index.md`` for MyST, with the pictures of its ``outputs/`` folder. Links between lessons
and chapters become page links, links to other files point at the repository, and a lesson page links its script
and notebook. A file is rewritten only when its content changes, so unchanged lessons are not read again. A link
whose target is missing is reported as a warning.

Enable it in ``docs/conf.py``::

    sys.path.insert(0, str(ROOT / "scripts"))
    extensions.append("devkit.tutorial_pages")

The project root is the nearest folder above ``conf.py`` with a ``pyproject.toml``, whose ``[project.urls]`` gives the
repository. Outside a build, ``course(docs_folder)`` gives the same pages to a project's tests.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

try:
    from sphinx.util import logging
except ImportError:
    import logging

__all__ = ["Course", "course", "setup"]

#: The folder under the docs sources the pages are written to; everything else in it is removed
TARGET = "tutorial"
#: ``[project.urls]`` keys that name the repository, in the order tried (any case)
URL_KEYS = ("repository", "source", "source code", "homepage")
SKIP = ("__pycache__", ".ipynb_checkpoints", "outputs")

PICTURE = re.compile(r'<p align="center">\s*<img src="([^"]+)" alt="([^"]*)"(?: width="(\d+)")?\s*/?>\s*</p>')
LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
HEADING = re.compile(r"(?m)^# (.+)$")
NUMBER = re.compile(r"^(\d+)_")
LOGGER = logging.getLogger(__name__)


def _picture(match: re.Match[str]) -> str:
    src, alt, width = match[1], match[2], match[3]
    lines = [f"```{{image}} {src}", f":alt: {alt}"]
    if width:
        lines.append(f":width: {width}px")
    return "\n".join([*lines, ":align: center", "```"])


def _write(path: Path, data: bytes) -> None:
    if not path.exists() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


@dataclass(frozen=True)
class Course:
    """One project's tutorial and how its pages are written; see ``course`` and the ``tutorial_*`` config values."""

    root: Path
    source: Path
    repository: str
    branch: str = "main"
    overview_title: str = "Course overview"
    skip: tuple[str, ...] = SKIP
    scripts_first: bool = True
    keep_missing_links: bool = False

    def _url(self, path: Path) -> str:
        """The repository URL of *path*: a folder's tree or a file's blob."""
        kind = "tree" if path.is_dir() else "blob"
        return f"{self.repository}/{kind}/{self.branch}/{path.relative_to(self.root).as_posix()}"

    def _link(self, match: re.Match[str], folder: Path) -> str:
        text, target = match[1], match[2]
        if re.match(r"^[a-z]+:|^#", target):
            return match[0]
        path_part, _, anchor = target.partition("#")
        path = (folder / path_part).resolve()
        suffix = f"#{anchor}" if anchor else ""
        if path.is_dir() and (path / "README.md").exists() and path.is_relative_to(self.source):
            page = Path(os.path.relpath(path, folder)) / "index.md"
            return f"[{text}]({page.as_posix()}{suffix})"
        if path.exists():
            return f"[{text}]({self._url(path)}{suffix})"
        if self.keep_missing_links:
            return match[0]
        LOGGER.warning("tutorial link to a missing file: %s in %s", target, folder / "README.md")
        return text

    def _number(self, folder: Path) -> str:
        """``"1.2"`` for ``01_basics/02_colors``, ``"1"`` for ``01_basics``."""
        parts = [NUMBER.match(part) for part in folder.relative_to(self.source).parts]
        return ".".join(str(int(found[1])) for found in parts if found)

    def _files_line(self, folder: Path) -> str:
        """Links to a lesson's script and notebook in the repository."""
        files = sorted(path for path in folder.iterdir() if path.suffix in (".py", ".ipynb"))
        if self.scripts_first:
            files.sort(key=lambda path: path.suffix != ".py")
        if not files:
            return ""
        links = " · ".join(f"[`{path.name}`]({self._url(path)})" for path in files)
        return f"\n**Files:** {links} · [the lesson folder]({self._url(folder)})\n"

    def page(self, folder: Path) -> str:
        """The site page of the README in *folder*."""
        folder = folder.resolve()
        text = (folder / "README.md").read_text(encoding="utf-8")
        text = PICTURE.sub(_picture, text)
        text = LINK.sub(lambda match: self._link(match, folder), text)
        if folder == self.source:
            text = HEADING.sub(lambda found: f"# {self.overview_title}", text, count=1)
        elif folder.parent != self.source:
            text = HEADING.sub(lambda found: f"# {self._number(folder)} {found[1]}", text, count=1)
            head, _, rest = text.partition("\n")
            text = f"{head}\n{self._files_line(folder)}{rest}"
        children = sorted(path for path in folder.iterdir() if path.is_dir() and (path / "README.md").exists())
        if children and folder != self.source:
            entries = "\n".join(f"{child.name}/index" for child in children)
            text = text.rstrip() + f"\n\n```{{toctree}}\n:hidden:\n:maxdepth: 1\n\n{entries}\n```\n"
        return text

    def generate(self, out: Path) -> list[Path]:
        """Write the tutorial pages and their pictures under *out*; remove every other file there."""
        written: list[Path] = []
        for readme in sorted(self.source.rglob("README.md")):
            folder = readme.parent
            if set(self.skip) & set(folder.relative_to(self.source).parts):
                continue
            target = out / folder.relative_to(self.source)
            _write(target / "index.md", self.page(folder).encode("utf-8"))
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


def _project_root(start: Path) -> Path:
    for folder in (start, *start.parents):
        if (folder / "pyproject.toml").is_file():
            return folder
    raise RuntimeError(f"no pyproject.toml in {start} or any folder above it")


def _repository(root: Path) -> str:
    """The repository URL in ``[project.urls]`` of *root*'s ``pyproject.toml``."""
    if sys.version_info >= (3, 11):
        import tomllib
    else:  # Python 3.10
        try:
            import tomli as tomllib  # pyright: ignore[reportMissingImports]
        except ImportError as exc:  # the dev extra installs it
            raise ImportError("the devkit needs tomli on Python < 3.11: pip install tomli") from exc

    with open(root / "pyproject.toml", "rb") as file:
        urls = tomllib.load(file).get("project", {}).get("urls", {})
    found = {key.lower(): url for key, url in urls.items()}
    for key in URL_KEYS:
        if key in found:
            return found[key]
    raise RuntimeError(f"{root / 'pyproject.toml'} names no repository in [project.urls] "
                       f"({', '.join(URL_KEYS)}); set tutorial_repository in conf.py")


def course(confdir: Path | str, *, source: str = "tutorial", repository: str = "", **options: Any) -> Course:
    """The ``Course`` of the project whose docs configuration is in *confdir*.

    *source* is relative to the project root; an empty *repository* is read from ``pyproject.toml``; *options* are
    the other fields of ``Course``.
    """
    root = _project_root(Path(confdir).resolve())
    folder = (root / source).resolve()
    if not folder.is_dir():
        raise RuntimeError(f"no tutorial folder: {folder}")
    url = (repository or _repository(root)).rstrip("/")
    return Course(root=root, source=folder, repository=url, **options)


def _build(app: Any) -> None:
    options = {field.name: getattr(app.config, f"tutorial_{field.name}") for field in fields(Course) if field.name != "root"}
    course(app.confdir, **options).generate(Path(app.srcdir) / TARGET)


def setup(app: Any) -> dict[str, Any]:
    app.add_config_value("tutorial_source", "tutorial", "env")
    app.add_config_value("tutorial_repository", "", "env")
    app.add_config_value("tutorial_branch", "main", "env")
    app.add_config_value("tutorial_overview_title", "Course overview", "env")
    app.add_config_value("tutorial_skip", SKIP, "env", [list, tuple, set])
    app.add_config_value("tutorial_scripts_first", True, "env")
    app.add_config_value("tutorial_keep_missing_links", False, "env")
    app.connect("builder-inited", _build)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
