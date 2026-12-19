"""
The ``stubpy`` argument parser: ``generate`` (the default), ``check`` and ``render``.
"""
from __future__ import annotations

import argparse
from typing import Any

from stubpy.config import deprecated_flag, renamed_value_message, warn_deprecated
from stubpy.config.options import AliasStyle, Merge, UnionStyle, VersionBranches

from ._argparse import Parser
from .docstrings import add_parser as add_docstrings_parser

COMMANDS = ("generate", "check", "render", "docstrings")

_DESCRIPTION = """\
Generate .pyi stubs, with **kwargs / *args traced to the parameters they forward to.

A TARGET is a .py file, a folder, a quoted glob ("src/**/*.py") or a dotted
module name (mypkg.core).  With no TARGET, the 'targets' and 'modules' of the
nearest stubpy.toml or [tool.stubpy] table are used; CLI flags override the file.
"""

_EPILOG = """\
examples:
  stubpy mod.py                      write mod.pyi next to mod.py
  stubpy src/mypkg -o stubs          write stubs/mypkg/**/*.pyi
  stubpy check src/mypkg -o stubs --diff
  stubpy render mypkg.core --no-import   source analysis only, nothing executed
  stubpy generate -m mypkg._native -o stubs   stub a compiled module by name
  stubpy docstrings sync mypkg/_native.pyi    runtime docstrings into a hand-written stub

exit codes: 0 ok, 1 stale stubs or failed modules, 2 usage error or unknown target
"""


def build_parser() -> argparse.ArgumentParser:
    """Build the ``stubpy`` argument parser.

    Returns
    -------
    argparse.ArgumentParser
        The parser with the ``generate``, ``check``, ``render`` and
        ``docstrings`` sub-commands.

    See Also
    --------
    with_default_command : Insert ``generate`` when no sub-command is given.

    Examples
    --------
    >>> args = build_parser().parse_args(["check", "mod.py", "--diff"])
    >>> args.command, args.targets, args.diff
    ('check', ['mod.py'], True)
    """
    from stubpy import __version__

    shared = _shared_options()
    parser = Parser(
        prog="stubpy",
        description=_DESCRIPTION,
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"stubpy {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="{generate,check,render,docstrings}")

    gen = sub.add_parser(
        "generate", parents=[shared], help="write stubs (the default command)",
        description="Write .pyi stubs for each TARGET.",
    )
    _add_targets(gen)
    _add_output(gen)
    gen.add_argument("--dry-run", action="store_true", help="write nothing; list the stubs that would change")
    gen.add_argument("--diff", action="store_true", help="print a unified diff for each stub that changes")

    chk = sub.add_parser(
        "check", parents=[shared], help="exit 1 when stubs on disk are stale",
        description="Compare the stubs on disk with what 'generate' would write; nothing is written.",
    )
    _add_targets(chk)
    _add_output(chk)
    chk.add_argument("--diff", action="store_true", help="print a unified diff for each stale stub")

    ren = sub.add_parser(
        "render", parents=[_shared_options(render=True)], help="print one module's stub to stdout",
        description="Print the stub of one module to stdout; nothing is written.",
    )
    ren.add_argument("target", metavar="TARGET", help="a .py file, an extension module or a dotted module name")
    add_docstrings_parser(sub)
    return parser


def with_default_command(argv: list[str]) -> list[str]:
    """Prefix ``generate`` to the arguments unless a sub-command is given.

    Parameters
    ----------
    argv : list of str
        The command-line arguments without the program name.

    Returns
    -------
    list of str
        *argv* itself when it starts with a sub-command, ``-h``,
        ``--help`` or ``--version``, else *argv* with ``generate`` first.

    Examples
    --------
    >>> with_default_command(["mod.py"])
    ['generate', 'mod.py']
    >>> with_default_command(["check", "mod.py"])
    ['check', 'mod.py']
    """
    if argv and (argv[0] in COMMANDS or argv[0] in ("-h", "--help", "--version")):
        return argv
    return ["generate", *argv]


def _add_targets(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "targets", nargs="*", metavar="TARGET",
        help="files, extension modules, folders, quoted globs or dotted module names "
             "(default: the configured targets)",
    )
    p.add_argument(
        "-m", "--module", dest="modules", action="append", default=[], metavar="MODULE",
        help="an importable module (compiled or not) to stub by dotted name; repeatable",
    )


def _add_output(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "-o", "--output-dir", dest="output_dir", metavar="OUT",
        help="a .pyi file for a single file target, otherwise a stub root folder "
             "(default: output_dir from the config, else next to each source)",
    )


def _alias_style(text: str) -> str:
    renamed = renamed_value_message("alias_style", text)
    if renamed:
        raise argparse.ArgumentTypeError(renamed)
    return text


def _flag(p: argparse._ActionsContainer, name: str, field: str, value: object, text: str) -> None:
    p.add_argument(name, dest=field, action="store_const", const=value, default=None, help=text)


def _switch(p: argparse._ActionsContainer, *names: str, field: str, text: str) -> None:
    """A ``--x/--no-x`` pair writing ``True`` / ``False`` (``None`` when neither is given)."""
    p.add_argument(*names, dest=field, action=argparse.BooleanOptionalAction, default=None, help=text)


class _Deprecated(argparse.Action):
    """A hidden old spelling of a flag: warns, then stores its value on the current field."""

    def __call__(self, parser: argparse.ArgumentParser, namespace: argparse.Namespace, values: Any,
                 option_string: str | None = None) -> None:
        flag = option_string or self.option_strings[0]
        warn_deprecated(flag, deprecated_flag(flag) or flag)
        setattr(namespace, self.dest, not flag.startswith("--no-") if self.nargs == 0 else values)


def _deprecated(p: argparse._ActionsContainer, old: str, field: str, **kwargs: Any) -> None:
    names = [old, "--no-" + old[2:]] if not kwargs else [old]
    p.add_argument(*names, dest=field, action=_Deprecated, default=None, help=argparse.SUPPRESS,
                   **(kwargs or {"nargs": 0}))


def _shared_options(render: bool = False) -> argparse.ArgumentParser:
    """Return a parent parser with the options every sub-command takes; each maps onto a Config field.

    For ``render`` the options that only matter when writing or comparing files are hidden from
    ``--help`` (still accepted, with no effect).
    """
    def files_only(text: str) -> str:
        return argparse.SUPPRESS if render else text

    p = argparse.ArgumentParser(add_help=False)
    imp = p.add_argument_group("imports")
    imp.add_argument("--imports", choices=["all", "none", "stdlib"],
                     help="which modules may be imported: all (default), none (source analysis only) or stdlib")
    _flag(imp, "--no-import", "imports", "none", "same as --imports none")
    imp.add_argument("--allow-import", dest="allow_imports", metavar="NAME", action="append", default=[],
                     help="also allow importing NAME (pkg or pkg.*) on top of the stdlib; repeatable "
                          "(config: allow_imports)")
    imp.add_argument("--deny-import", dest="deny_imports", metavar="NAME", action="append", default=[],
                     help="never import NAME (pkg or pkg.*); repeatable")
    imp.add_argument("--import-timeout", dest="import_timeout", metavar="SECONDS", type=float,
                     help="stop with exit code 2 when one module takes longer than SECONDS to import "
                          "(default: 300; 0 disables)")
    _switch(imp, "--isolate-imports", field="isolate_imports",
            text="import each module in a child process first; one that exceeds --import-timeout is "
                 "stubbed from source instead of stopping the run (default: off)")

    content = p.add_argument_group("stub content")
    _switch(content, "--include-private", field="include_private", text="stub names starting with '_' (default: off)")
    _switch(content, "--respect-all", field="respect_all",
            text="stub only the names __all__ lists, when it is defined (default: on)")
    _switch(content, "--include-docstrings", field="include_docstrings",
            text="use docstrings as stub bodies (default: off)")
    _switch(content, "--infer-types", field="infer_types",
            text="fill missing types from NumPy / Google / Sphinx docstrings (default: off)")
    _switch(content, "--forward-kwargs", field="forward_kwargs",
            text="expand **kwargs into the parameters it forwards to (default: on)")
    _switch(content, "--forward-args", field="forward_args",
            text="expand *args into the positional parameters it forwards to (default: on)")
    _switch(content, "--types-from-base", field="types_from_base",
            text="give untyped method overrides the types of the base method they override (default: on)")
    _switch(content, "--forward-docs", field="forward_docs",
            text="add the descriptions of expanded *args / **kwargs parameters to the docstring (default: on)")
    content.add_argument("--forward-docs-limit", dest="forward_docs_limit", metavar="N", type=int,
                         help="most forwarded entries added to one docstring; above it a See Also reference "
                              "is added instead (default: 15)")
    for old, field in (("--resolve-kwargs", "forward_kwargs"), ("--resolve-args", "forward_args"),
                       ("--inherit-types", "types_from_base"), ("--forwarded-docs", "forward_docs")):
        _deprecated(content, old, field)
    _deprecated(content, "--forwarded-docs-limit", "forward_docs_limit", type=int)
    _switch(content, "--array-metadata", field="array_metadata",
            text="keep nanobind ndarray shape / order / device as Annotated[NDArray[...], dict(...)] (default: off)")
    content.add_argument("--union-style", choices=[s.value for s in UnionStyle],
                         help="X | None (modern, default) or Optional[X]")
    content.add_argument(
        "--alias-style", choices=[s.value for s in AliasStyle], type=_alias_style,
        metavar="{" + ",".join(s.value for s in AliasStyle) + "}",
        help="X: TypeAlias = ... (legacy, default), type X = ... (pep695), or auto",
    )
    content.add_argument(
        "--version-branches", choices=[s.value for s in VersionBranches],
        help="copy sys.version_info / sys.platform branches into the stub (emit, default) "
             "or keep only this interpreter's branch (resolve)",
    )
    content.add_argument(
        "--target-python", metavar="X.Y",
        help="oldest Python the stubs must import on; newer typing names come from typing_extensions (default: 3.10)",
    )
    content.add_argument("--line-length", dest="line_length", metavar="N", type=int,
                         help="columns a def may use on one line before its parameters wrap (default: 88, or ruff's "
                              "line-length; 0 wraps every signature with more than two parameters)")

    out = p.add_argument_group("output")
    out.add_argument(
        "--merge", choices=[m.value for m in Merge],
        help=files_only("keep manual blocks and edits outside generated regions. auto (default): merge into "
                        "stubs that have '# stubpy:' markers, overwrite the rest; always: also wrap new stubs "
                        "in a generated region, leave stubs without markers unchanged (with a warning); "
                        "never: overwrite every stub"),
    )
    _switch(out, "--prune", field="prune",
            text=files_only("remove (generate) or report (check) stubs no module produced; git-tracked stubs "
                            "are kept (default: off)"))
    _switch(out, "--stub-package", field="stub_package",
            text=files_only("write <OUT>/<pkg>-stubs/, a PEP 561 stub-only distribution (needs -o; default: off)"))
    _switch(out, "--cache", field="cache",
            text=files_only("reuse the stubs of modules unchanged since the last run (default: off)"))
    out.add_argument("--cache-dir", dest="cache_dir", metavar="PATH",
                     help=files_only("folder of the run cache (default: .stubpy_cache)"))

    sel = p.add_argument_group("selection")
    sel.add_argument(
        "--exclude", metavar="PATTERN", action="append", default=[],
        help=files_only("pattern of files or folders to skip, replacing the defaults (hidden, build output, "
                        "<non-identifier>); repeatable"),
    )
    sel.add_argument("--extend-exclude", dest="extend_exclude", metavar="PATTERN", action="append", default=[],
                     help=files_only("pattern to skip on top of the defaults; repeatable"))
    sel.add_argument("--show-excluded", action="store_true",
                     help=files_only("list every skipped file and the pattern that matched"))

    chk = p.add_argument_group("checks")
    _switch(chk, "--typecheck", field="typecheck",
            text=files_only("type-check the stubs with mypy (or pyright); each error is a WARNING "
                            "(a failure with --strict; default: off)"))
    _switch(chk, "--strict", field="strict", text="count warnings as failures (default: off)")

    run = p.add_argument_group("config and reporting")
    run.add_argument("--config", metavar="PATH", help="read options from this stubpy.toml or pyproject.toml "
                                                      "instead of searching for one")
    run.add_argument("--no-config", action="store_true", help="ignore stubpy.toml and [tool.stubpy]")
    _switch(run, "-v", "--verbose", field="verbose", text="print every diagnostic, INFO included (default: off)")
    run.add_argument("-q", "--quiet", action="store_true", help="print errors only")
    return p
