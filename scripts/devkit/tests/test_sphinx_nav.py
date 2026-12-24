"""``devkit.sphinx_nav`` loads in a docs environment: no typer, only Sphinx."""
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2]


def test_imports_without_typer():
    code = ("import sys; sys.modules['typer'] = None; import devkit.sphinx_nav as n; "
            "assert n.setup.__module__ == 'devkit.sphinx_nav'; assert 'devkit._app' not in sys.modules")
    subprocess.run([sys.executable, "-c", code], cwd=SCRIPTS, check=True)


def test_configure_adds_templates_static_and_key():
    import devkit.sphinx_nav as nav

    class Config:
        project = "demo"
        templates_path: list[str] = ["_templates"]
        html_static_path: list[str] = []
        html_context: dict = {}

    class App:
        def __init__(self):
            self.js = []

        def add_js_file(self, name, **attrs):
            self.js.append((name, attrs))

    app, config = App(), Config()
    nav._configure(app, config)
    assert config.templates_path[0] == "_templates"
    assert (Path(config.templates_path[-1]) / "sidebar" / "scroll-end.html").is_file()
    assert (Path(config.html_static_path[-1]) / nav.SCRIPT).is_file()
    assert config.html_context["devkit_sidebar_key"] == "demo-sidebar"
    assert app.js == [(nav.SCRIPT, {"data-storage-key": "demo-sidebar"})]
