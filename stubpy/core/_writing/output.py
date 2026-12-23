"""
Turning a rendered stub into its file: kept hand-written stubs, merges, placeholders and atomic writes.
"""
from __future__ import annotations

import contextlib
import os
import tempfile
from dataclasses import replace
from pathlib import Path

from stubpy.analysis.extension_files import is_extension_file
from stubpy.analysis.loader import find_import_target
from stubpy.config.options import Config, Merge
from stubpy.core._constants import INIT_PYI_PLACEHOLDER, KEPT_STUB_PREFIX, STUB_EOL_PROBE
from stubpy.merge import has_markers, read_and_merge
from stubpy.state.diagnostics import Diagnostic, Level, Stage

from ..results import Report, StubResult
from ..targets import Job


def keeps_handwritten(job: Job, output: str | os.PathLike[str] | None, cfg: Config) -> bool:
    """True for an extension module whose stub already sits next to it and nothing asked to replace it."""
    return output is None and (is_extension_file(job.source) or job.source.suffix == ".pyx") \
        and job.output.is_file() and not merges_into(job.output, cfg)


def merges_into(path: Path, cfg: Config) -> bool:
    """Whether the stub at *path* is merged into: ``merge`` is ``"always"``, or ``"auto"`` and the stub has markers."""
    if cfg.merge != Merge.AUTO:
        return cfg.merge == Merge.ALWAYS
    try:
        return has_markers(path.read_bytes().decode("utf-8", "replace"))
    except OSError:
        return False


def kept_result(job: Job) -> StubResult:
    """The result for an existing stub left untouched: no output, so it is neither written nor compared."""
    note = Diagnostic(Level.INFO, Stage.GENERATOR, job.source.name,
                      f"{KEPT_STUB_PREFIX} {job.output.name}; use an output folder or --merge never to regenerate it, "
                      "or 'stubpy docstrings sync' to refresh its docstrings")
    return StubResult("", (note,), job.source, module_name_of(job.source), None)


def merged_result(result: StubResult, cfg: Config) -> tuple[StubResult, bool]:
    """Return *result* with its text merged into the existing stub, and whether it was merged.

    A merge happens when :func:`merges_into` says so.  A stub that cannot be
    merged safely gets an ERROR and is not written; one without markers is
    left alone (no output) with a WARNING.
    """
    if not result.ok or result.output is None or not merges_into(result.output, cfg):
        return result, False
    merged = read_and_merge(result.output, result.text)
    name = result.source.name if result.source else ""
    levels = {"info": Level.INFO, "warning": Level.WARNING, "error": Level.ERROR}
    notes = tuple(Diagnostic(levels[n.level], Stage.GENERATOR, name, n.message) for n in merged.notes)
    if merged.text is None:
        return replace(result, text="", output=result.output if not merged.ok else None,
                       diagnostics=(*result.diagnostics, *notes)), True
    return replace(result, text=merged.text, diagnostics=(*result.diagnostics, *notes)), True


def placeholder_result(job: Job) -> StubResult:
    """Return the result for a package folder's placeholder ``__init__.pyi``."""
    return StubResult(INIT_PYI_PLACEHOLDER, (), job.source, module_name_of(job.source / "__init__.py"), job.output)


def finish_result(result: StubResult, report: Report, raw: bool = False) -> None:
    """Record *result* and write its stub (``generate``) or compare it with the file on disk (``check``).

    *raw* text (a merge) keeps its own line endings; other text
    is written with the platform's.
    """
    report.results.append(result)
    if not result.ok or result.output is None:
        return
    if report.action == "check":
        existing = None
        if result.output.is_file():
            existing = result.output.read_bytes().decode("utf-8", "replace") if raw else                 result.output.read_text(encoding="utf-8")
        if existing != result.text:
            report.stale.append(result.output)
        return
    if _same_text(result.output, result.text, raw):
        report.unchanged.append(result.output)
        return
    write_atomic(result.output, result.text, raw)
    report.written.append(result.output)


def _same_text(path: Path, text: str, raw: bool) -> bool:
    """True when the file at *path* already holds *text* as :func:`write_atomic` would write it."""
    try:
        existing = path.read_bytes().decode("utf-8") if raw else path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return existing == text


def write_atomic(path: Path, text: str, raw: bool = False) -> None:
    """Write *text* to a temporary file beside *path*, then replace *path* with it.

    Missing parent folders are created, and the temporary file is removed if
    the write fails.

    Parameters
    ----------
    path : pathlib.Path
        The file to write.
    text : str
        The content, UTF-8 encoded.
    raw : bool, optional
        Write line endings exactly as they are in *text*.  Otherwise ``\\n`` is
        written, or ``\\r\\n`` when the file being replaced already uses it.
        Defaults to ``False``.  A file whose content would not change is left untouched.

    Raises
    ------
    OSError
        If the file cannot be written or replaced.

    Examples
    --------
    >>> import pathlib, tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     target = pathlib.Path(folder) / "pkg" / "m.pyi"
    ...     write_atomic(target, "x: int\\n")
    ...     target.read_text(encoding="utf-8")
    'x: int\\n'
    """
    existing = _existing(path)
    newline = "" if raw else ("\r\n" if existing is not None and b"\r\n" in existing[:STUB_EOL_PROBE] else "\n")
    if existing is not None and existing == (text if raw else text.replace("\n", newline)).encode("utf-8"):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _existing(path: Path) -> bytes | None:
    """The current bytes of *path*, or ``None`` when it does not exist (one open per write)."""
    try:
        return path.read_bytes()
    except OSError:
        return None


def module_name_of(path: Path) -> str:
    target = find_import_target(path)
    return target.name if target is not None else path.stem
