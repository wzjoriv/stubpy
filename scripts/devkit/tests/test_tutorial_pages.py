"""``devkit.tutorial_pages``: the repository URL from pyproject.toml or conf.py, and the pages it writes."""
import subprocess
import sys
from pathlib import Path

import pytest

import devkit.tutorial_pages as pages

SCRIPTS = Path(__file__).resolve().parents[2]


class App:
    def __init__(self, root: Path, **overrides):
        self.confdir = self.srcdir = str(root / "docs")
        self.config = type("Config", (), {})()
        self.events = {}
        self.overrides = overrides

    def add_config_value(self, name, default, rebuild, types=()):
        setattr(self.config, name, self.overrides.get(name, default))

    def connect(self, event, handler):
        self.events[event] = handler


def project(root: Path, urls: str = 'Repository = "https://example.org/me/demo/"') -> Path:
    files = {"pyproject.toml": f'[project]\nname = "demo"\n[project.urls]\n{urls}\n', "docs/conf.py": "",
             "tutorial/README.md": "# Demo\n\n[Basics](01_basics/) [gone](gone.txt)\n",
             "tutorial/01_basics/README.md": "# Basics\n",
             "tutorial/01_basics/01_first/README.md": "# First\n",
             "tutorial/01_basics/01_first/first.py": "", "tutorial/01_basics/01_first/first.ipynb": "",
             "tutorial/output/README.md": "# Written by a lesson\n"}
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def build(root: Path, **overrides) -> str:
    app = App(root, **overrides)
    pages.setup(app)
    app.events["builder-inited"](app)
    return (root / "docs" / "tutorial" / "01_basics" / "01_first" / "index.md").read_text(encoding="utf-8")


def test_imports_without_typer():
    code = "import sys; sys.modules['typer'] = None; import devkit.tutorial_pages; assert 'devkit._app' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], cwd=SCRIPTS, check=True)


def test_repository_comes_from_pyproject(tmp_path):
    text = build(project(tmp_path))
    blob = "https://example.org/me/demo/blob/main/tutorial/01_basics/01_first"
    assert text.startswith(f"# 1.1 First\n\n**Files:** [`first.py`]({blob}/first.py) · [`first.ipynb`]({blob}/first.ipynb)")


@pytest.mark.parametrize("urls, expected", [
    ('Homepage = "https://example.org/home"\n"Source Code" = "https://example.org/code"', "https://example.org/code"),
    ('homepage = "https://example.org/home"', "https://example.org/home"),
])
def test_url_keys_in_order(tmp_path, urls, expected):
    assert pages.course(project(tmp_path, urls) / "docs").repository == expected


def test_conf_overrides_pyproject(tmp_path):
    text = build(project(tmp_path, ""), tutorial_repository="https://example.org/fork", tutorial_branch="dev")
    assert "https://example.org/fork/tree/dev/tutorial/01_basics/01_first" in text


def test_no_repository_is_an_error(tmp_path):
    with pytest.raises(RuntimeError, match="tutorial_repository"):
        pages.course(project(tmp_path, "") / "docs")


def test_options_for_missing_links_skip_and_file_order(tmp_path):
    root = project(tmp_path)
    build(root)
    out = root / "docs" / "tutorial"
    assert "[gone]" not in (out / "index.md").read_text(encoding="utf-8")
    assert (out / "output" / "index.md").exists()
    text = build(root, tutorial_keep_missing_links=True, tutorial_scripts_first=False, tutorial_skip=[*pages.SKIP, "output"])
    assert "[gone](gone.txt)" in (out / "index.md").read_text(encoding="utf-8")
    assert not (out / "output").exists()
    assert text.index("first.ipynb") < text.index("first.py")
