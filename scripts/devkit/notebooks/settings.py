"""``[tool.devkit.notebooks]``: where the lessons are, where their notebooks and READMEs go, how they run."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import ConfigError, root_path, typed

__all__ = ["Settings", "WHERE", "load"]

WHERE = "tool.devkit.notebooks"
DEFAULT_SOURCE = "tutorial"
DEFAULT_PATTERN = "*.py"
DEFAULT_TIMEOUT = 600
DEFAULT_KERNEL = "python3"
DEFAULT_ASSETS = "outputs"
DEFAULT_WIDTH = 480
DEFAULT_MAX_LINES = 40


@dataclass(frozen=True)
class Settings:
    """The validated ``[tool.devkit.notebooks]`` table."""

    source: Path
    out: Path
    pattern: str
    exclude: list[str]
    timeout: int
    kernel: str
    execute: bool
    drop: list[str]
    hook_spec: str
    link_notebooks: bool
    next_links: bool
    readme: bool
    readme_index: bool
    readme_title: str
    readme_assets: str
    readme_width: int
    readme_max_lines: int

    def scripts(self, names: list[str] | None) -> list[Path]:
        found = [p for p in sorted(self.source.glob(self.pattern))
                 if p.name not in self.exclude and not p.name.startswith("_")]
        if names:
            found = [p for p in found if p.stem in names or p.name in names or p.parent.name in names]
        return found

    def target(self, script: Path) -> Path:
        """Beside the script when notebooks go to the source folder (one folder per example), else in ``out``."""
        return script.with_suffix(".ipynb") if self.out == self.source else self.out / f"{script.stem}.ipynb"


def load(cfg: dict[str, Any]) -> Settings:
    """Read and check the table *cfg*."""
    source = Path(root_path(typed(cfg, "source", str, DEFAULT_SOURCE, WHERE)))
    s = Settings(
        source=source,
        out=Path(root_path(typed(cfg, "out", str, str(source), WHERE))),
        pattern=typed(cfg, "pattern", str, DEFAULT_PATTERN, WHERE),
        exclude=typed(cfg, "exclude", list, [], WHERE),
        timeout=typed(cfg, "timeout", int, DEFAULT_TIMEOUT, WHERE),
        kernel=typed(cfg, "kernel", str, DEFAULT_KERNEL, WHERE),
        execute=typed(cfg, "execute", bool, True, WHERE),
        drop=typed(cfg, "drop", list, [], WHERE),
        hook_spec=typed(cfg, "outputs", str, "", WHERE),
        link_notebooks=typed(cfg, "link_notebooks", bool, True, WHERE),
        next_links=typed(cfg, "next_links", bool, False, WHERE),
        readme=typed(cfg, "readme", bool, False, WHERE),
        readme_index=typed(cfg, "readme_index", bool, False, WHERE),
        readme_title=typed(cfg, "readme_title", str, "", WHERE),
        readme_assets=typed(cfg, "readme_assets", str, DEFAULT_ASSETS, WHERE),
        readme_width=typed(cfg, "readme_width", int, DEFAULT_WIDTH, WHERE),
        readme_max_lines=typed(cfg, "readme_max_lines", int, DEFAULT_MAX_LINES, WHERE),
    )
    if not all(isinstance(name, str) for name in s.exclude):
        raise ConfigError(f"[{WHERE}] exclude must be a list of file names")
    if not all(isinstance(kind, str) for kind in s.drop):
        raise ConfigError(f"[{WHERE}] drop must be a list of mimetypes such as 'image/png'")
    return s
