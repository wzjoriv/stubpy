"""
Furo sidebar that stays put between pages: the clicked link opens the next page at the same height, before it is drawn,
and the browser fetches a docs page while the pointer rests on its link.

Enable it in ``docs/conf.py``::

    sys.path.insert(0, str(ROOT / "scripts"))
    extensions.append("devkit.sphinx_nav")

A project's own ``_templates/sidebar/scroll-end.html`` still wins: these templates come last.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
SCRIPT = "devkit-sidebar.js"


def _storage_key(project: str) -> str:
    """The ``sessionStorage`` key one project's pages share, so two docs sites on one host do not mix."""
    return f"{project or 'docs'}-sidebar"


def _configure(app: Any, config: Any) -> None:
    config.templates_path = [*config.templates_path, str(HERE / "templates")]
    config.html_static_path = [*config.html_static_path, str(HERE / "static")]
    config.html_context = {**config.html_context, "devkit_sidebar_key": _storage_key(config.project)}
    app.add_js_file(SCRIPT, **{"data-storage-key": _storage_key(config.project)})


def setup(app: Any) -> dict[str, Any]:
    app.connect("config-inited", _configure)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
