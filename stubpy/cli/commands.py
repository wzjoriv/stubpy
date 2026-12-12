"""
CLI commands: config assembly and the ``generate`` / ``check`` / ``render`` runs.
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

from stubpy._deprecated import StubpyDeprecationWarning, both, message
from stubpy.cli._constants import EXIT_FAILED, EXIT_OK
from stubpy.config import Config, load_config
from stubpy.config.files import load_config_file
from stubpy.core.api import check, generate, render
from stubpy.core.results import Report, counts_tail, stubs_word

from ._report import Printer

_OLDEST_TARGET = Config().target_version

_OVERRIDES = (
    "imports", "import_timeout", "isolate_imports", "include_private", "include_docstrings", "infer_types", "merge",
    "resolve_kwargs", "resolve_args", "respect_all", "union_style", "alias_style", "version_branches",
    "verbose", "strict", "target_python", "line_length", "array_metadata", "cache", "cache_dir", "stub_package",
    "typecheck", "prune",
)


_INCREMENTAL_FLAGS = {True: "--incremental", "auto": "--incremental=auto", False: "--no-incremental"}
_MERGE_VALUES = {True: "always", "auto": "auto", False: "never"}


def use_current_flags(args: argparse.Namespace) -> None:
    """Move the values of deprecated flags onto their replacements, warning on stderr for each.

    Parameters
    ----------
    args : argparse.Namespace
        The parsed command line; changed in place.

    Raises
    ------
    ValueError
        If a deprecated flag is given together with its replacement.
    """
    isolate = getattr(args, "isolate", None)
    incremental = getattr(args, "incremental", None)
    moves = [
        ("output", "--output", "output_dir", "--output-dir", getattr(args, "output", None)),
        ("isolate", "--isolate" if isolate else "--no-isolate", "isolate_imports",
         "--isolate-imports" if isolate else "--no-isolate-imports", isolate),
        ("incremental", _INCREMENTAL_FLAGS.get(incremental, ""), "merge",
         f"--merge {_MERGE_VALUES.get(incremental)}", _MERGE_VALUES.get(incremental)),
    ]
    for old, old_flag, new, new_flag, value in moves:
        if getattr(args, old, None) is None:
            continue
        if getattr(args, new, None) is not None:
            raise ValueError(both(old_flag, new_flag.split()[0]))
        print(f"stubpy: warning: {message(old_flag, new_flag)}", file=sys.stderr)
        setattr(args, new, value)
        setattr(args, old, None)
    if getattr(args, "alias_style", None) == "compatible":
        print(f"stubpy: warning: {message('--alias-style compatible', '--alias-style legacy')}", file=sys.stderr)
        args.alias_style = "legacy"


def _load(load: object, *args: object) -> Config:
    """Call a config loader, printing its deprecation warnings on stderr as one-line warnings."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cfg: Config = load(*args)  # type: ignore[operator]
    for item in caught:
        if issubclass(item.category, StubpyDeprecationWarning):
            print(f"stubpy: warning: {item.message}", file=sys.stderr)
        else:
            warnings.warn_explicit(item.message, item.category, item.filename, item.lineno)
    return cfg


def config_from_args(args: argparse.Namespace) -> Config:
    """Build the run configuration from the command line.

    Loads the nearest config file (the ``--config`` file, nothing with
    ``--no-config``) and applies the flags given on the command line over
    it.  Warns on stderr when ``target_python`` is older than the oldest
    Python stubpy supports.

    Parameters
    ----------
    args : argparse.Namespace
        The parsed command line.

    Returns
    -------
    Config
        The effective configuration.

    Raises
    ------
    ValueError
        If both ``--config`` and ``--no-config`` are given, or the config
        file is invalid.

    Examples
    --------
    >>> from stubpy.cli.parser import build_parser
    >>> ns = build_parser().parse_args(["generate", "--no-config", "--strict"])
    >>> config_from_args(ns).strict
    True
    """
    use_current_flags(args)
    targets = getattr(args, "targets", None) or ([args.target] if getattr(args, "target", None) else [])
    if getattr(args, "config", None) and args.no_config:
        raise ValueError("--config and --no-config cannot be used together")
    if getattr(args, "config", None):
        base = _load(load_config_file, args.config)
    else:
        base = Config() if args.no_config else _load(load_config, _search_start(targets))
    changes = {name: getattr(args, name) for name in _OVERRIDES if getattr(args, name, None) is not None}
    if getattr(args, "exclude", None):
        changes["exclude"] = tuple(args.exclude)
    if getattr(args, "extend_exclude", None):
        changes["extend_exclude"] = (*base.extend_exclude, *args.extend_exclude)
    if getattr(args, "allow_imports", None):
        current = base.imports if isinstance(base.imports, tuple) else ()
        changes["imports"] = (*current, *args.allow_imports)
    if getattr(args, "deny_imports", None):
        changes["deny_imports"] = (*base.deny_imports, *args.deny_imports)
    cfg = base.replace(**changes)
    if cfg.target_version < _OLDEST_TARGET:
        oldest = ".".join(map(str, _OLDEST_TARGET))
        print(f"stubpy: warning: target_python {cfg.target_python} is older than {oldest}, the oldest Python "
              "stubpy supports; the stubs may use typing names it lacks", file=sys.stderr)
    return cfg


def _search_start(targets: list[str]) -> Path:
    """Return the folder the config search starts from: the first existing target's, else the working folder."""
    for raw in targets:
        path = Path(raw)
        if path.exists():
            return path if path.is_dir() else path.parent
    return Path.cwd()


def _targets(args: argparse.Namespace) -> list[str] | None:
    """Positional targets plus ``-m`` modules, or ``None`` for the configured ones."""
    return [*args.targets, *args.modules] or None


def run_generate(args: argparse.Namespace, cfg: Config) -> int:
    """Run ``stubpy generate``: write stubs and report them.

    ``--dry-run`` only lists the stubs that would change and ``--diff``
    shows the changes.

    Parameters
    ----------
    args : argparse.Namespace
        The parsed command line.
    cfg : Config
        The effective configuration.

    Returns
    -------
    int
        ``0`` when every module succeeded, ``1`` when one failed.

    See Also
    --------
    run_check : Report stale stubs without writing.
    """
    out = Printer(args.quiet, cfg.verbose)
    if args.dry_run or args.diff:
        preview = check(_targets(args), args.output_dir, config=cfg)
        if args.dry_run:
            _show_excluded(args, cfg, preview, out)
        changing = set(preview.stale)
        for result in preview:
            if result.output in changing:
                if args.dry_run:
                    out.line(f"would write {out.rel(result.output)}")
                if args.diff:
                    sys.stdout.write(out.diff(result))
        if args.dry_run:
            out.diagnostics(preview)
            n = len(changing)
            out.line(f"Would write {n} {stubs_word(n)}, {len(preview.failed)} failed{counts_tail(preview)}.")
            return EXIT_OK if not preview.failed else EXIT_FAILED
    report = generate(_targets(args), args.output_dir, config=cfg)
    _show_excluded(args, cfg, report, out)
    for path in report.written:
        out.line(f"wrote {out.rel(path)}")
    for path in report.pruned:
        out.line(f"removed {out.rel(path)}")
    out.diagnostics(report)
    out.line(report.summary())
    return EXIT_OK if report.ok else EXIT_FAILED


def run_check(args: argparse.Namespace, cfg: Config) -> int:
    """Run ``stubpy check``: report stale stubs, with a diff under ``--diff``.

    Parameters
    ----------
    args : argparse.Namespace
        The parsed command line.
    cfg : Config
        The effective configuration.

    Returns
    -------
    int
        ``0`` when every stub is up to date, ``1`` when one is stale or
        a module failed.

    See Also
    --------
    run_generate : Write the stubs instead.
    """
    report = check(_targets(args), args.output_dir, config=cfg)
    out = Printer(args.quiet, cfg.verbose)
    _show_excluded(args, cfg, report, out)
    stale = set(report.stale)
    for result in report:
        if result.output in stale:
            label = "stale" if result.output.is_file() else "missing"
            out.line(f"{label} {out.rel(result.output)}")
            if args.diff:
                sys.stdout.write(out.diff(result))
    for path in report.pruned:
        out.line(f"orphan {out.rel(path)}")
    out.diagnostics(report)
    out.line(report.summary())
    if report.stale:
        hint = "" if args.diff else "; add --diff to see the changes"
        out.line(f"Run 'stubpy generate' with the same arguments to update them{hint}")
    return EXIT_OK if report.ok else EXIT_FAILED


def run_render(args: argparse.Namespace, cfg: Config) -> int:
    """Run ``stubpy render``: print one module's stub to stdout.

    Parameters
    ----------
    args : argparse.Namespace
        The parsed command line; ``args.target`` names the module.
    cfg : Config
        The effective configuration.

    Returns
    -------
    int
        ``0`` on success, ``1`` when the module failed (or warned, with
        ``strict``).

    See Also
    --------
    run_generate : Write the stubs to disk instead.
    """
    result = render(args.target, config=cfg)
    Printer(args.quiet, cfg.verbose).diagnostics(Report(results=[result], strict=cfg.strict))
    if result.ok:
        sys.stdout.write(result.text)
    failed = not result.ok or (cfg.strict and result.warnings)
    return EXIT_FAILED if failed else EXIT_OK


def _show_excluded(args: argparse.Namespace, cfg: Config, report: object, out: Printer) -> None:
    """List the skipped files with ``--show-excluded``, or as one INFO line under ``--verbose``."""
    excluded = getattr(report, "excluded", [])
    if getattr(args, "show_excluded", False):
        for path, pattern in excluded:
            out.line(f"excluded {out.rel(path)} ({pattern})")
    elif cfg.verbose and excluded:
        listed = ", ".join(f"{out.rel(p)} ({pat})" for p, pat in excluded)
        print(f"    [INFO] (targets) excluded {len(excluded)} file(s): {listed}", file=sys.stderr)
