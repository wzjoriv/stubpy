"""
Console reporting for CLI runs.
"""
from __future__ import annotations

import difflib
import os
import sys
from pathlib import Path

from stubpy.core.results import Report, StubResult
from stubpy.state.diagnostics import Level


class Printer:
    """Print run output: progress lines to stdout (unless quiet), diagnostics to stderr.

    Every line starts with a lower-case label: ``wrote``, ``would write``, ``removed``, ``stale``,
    ``missing``, ``orphan``, ``failed``, ``skipped`` or ``warning``.
    """

    def __init__(self, quiet: bool, verbose: bool) -> None:
        self.quiet = quiet
        self.verbose = verbose and not quiet

    def line(self, text: str) -> None:
        """Print *text* to stdout unless quiet."""
        if not self.quiet:
            print(text)

    def diagnostics(self, report: Report) -> None:
        """Print the diagnostics of failed and skipped results (all results when verbose) to stderr.

        A failed import is printed for every result, failed or not.
        """
        failed = {id(r) for r in report.failed}
        for result in report:
            skipped = result.ok and not result.text and bool(result.warnings)
            force = id(result) in failed
            if not (self.verbose or force or skipped or self.quiet) and result.import_failures:
                self._print("warning", result, result.import_failures)
                continue
            self.result_diagnostics(result, force=force, skipped=skipped)

    def result_diagnostics(self, result: StubResult, force: bool = False, skipped: bool = False) -> None:
        """Print one result's diagnostics: ERRORs and WARNINGs when *force* or *skipped*, everything when verbose."""
        if self.verbose:
            shown = list(result.diagnostics)
        elif force or skipped:
            shown = [d for d in result.diagnostics if d.level >= Level.WARNING]
        else:
            return
        if not shown:
            return
        if force:
            label = "failed" if not result.ok else "failed (strict)"
        else:
            label = "skipped" if skipped else "warning"
        self._print(label, result, shown)

    def _print(self, label: str, result: StubResult, shown: list) -> None:
        """Print *label*, the result's source and the *shown* diagnostics to stderr."""
        print(f"{label} {self.rel(result.source) if result.source else result.module_name}", file=sys.stderr)
        for d in shown:
            text = str(d) if self.verbose else f"[{d.level.name}] {d.symbol}: {d.message}"
            print(f"    {text}", file=sys.stderr)

    def diff(self, result: StubResult) -> str:
        """Return a unified diff from the stub on disk to the stub *result* would write."""
        path = result.output
        name = self.rel(path).replace(os.sep, "/") if path else result.module_name
        old = path.read_text(encoding="utf-8").splitlines(keepends=True) if path and path.is_file() else []
        lines = difflib.unified_diff(
            old, result.text.replace("\r\n", "\n").splitlines(keepends=True),
            fromfile=f"a/{name}" if old else "/dev/null", tofile=f"b/{name}",
        )
        return "".join(line if line.endswith("\n") else line + "\n" for line in lines)

    @staticmethod
    def rel(path: Path | None) -> str:
        """Return *path* relative to the working folder when it lies beneath it."""
        if path is None:
            return ""
        try:
            return str(Path(path).resolve().relative_to(Path.cwd().resolve()))
        except ValueError:
            return str(path)
