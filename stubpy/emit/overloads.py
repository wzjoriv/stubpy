"""
``@overload`` group stubs.
"""
from __future__ import annotations

import inspect

from stubpy.analysis.symbols.models import FunctionSymbol, OverloadGroup
from stubpy.resolve import get_hints_for_method, signature_of
from stubpy.state.context import StubContext

from ._constants import FUNCTION_SOURCE_DECORATORS
from ._defs.ast_params import build_ast_only_params
from ._defs.layout import format_def
from .annotations import annotation_to_str, format_param
from .annotations.params import raw_key
from .annotations.source import return_text
from .decorators import decorator_base_name, stub_decorator
from .docstrings import docstring_block
from .signature import generic_name, render_params, with_separators
from .typetext import bind_written_name, overload_decorator


def generate_overload_group_stub(group: OverloadGroup, ctx: StubContext) -> str:
    """Emit one ``@overload`` stub per variant in an overload group.

    The implementation itself is left out, per PEP 484; the pipeline
    suppresses its plain function stub.

    Parameters
    ----------
    group : OverloadGroup
        The overload group.
    ctx : StubContext
        The current run context.

    Returns
    -------
    str
        The distinct variant stubs, in source order, separated by blank lines, or ``""`` without variants.

    Examples
    --------
    >>> generate_overload_group_stub(OverloadGroup("f", 1), StubContext())
    ''
    """
    if not group.variants:
        return ""

    variant_stubs: list[str] = []
    for variant_sym in group.variants:
        inner = _generate_overload_variant(variant_sym, group, ctx)
        if inner and inner not in variant_stubs:
            variant_stubs.append(inner)

    return "\n\n".join(variant_stubs)


def _generate_overload_variant(sym: FunctionSymbol, group: OverloadGroup, ctx: StubContext) -> str:
    """Emit one ``@overload`` stub from the variant's own AST signature, else the live implementation."""
    is_async = sym.is_async
    if not is_async and group.live_func is not None:
        is_async = (
            inspect.iscoroutinefunction(group.live_func)
            or inspect.isasyncgenfunction(group.live_func)
        )
    keyword = "async def" if is_async else "def"

    raw_anns: dict[str, str] = sym.ast_info.raw_arg_annotations if sym.ast_info is not None else {}

    hints: dict = {}
    if sym.ast_info is not None and sym.ast_info.raw_params:
        params_with_hints = build_ast_only_params(sym.ast_info, skip_receiver=False)
    elif group.live_func is not None:
        sig = signature_of(group.live_func)
        live_params = list(sig.parameters.values()) if sig is not None else []
        hints = get_hints_for_method(group.live_func) if sig is not None else {}
        params_with_hints = [(p, hints) for p in live_params]
    else:
        params_with_hints = []

    params_with_hints = with_separators(params_with_hints)
    param_strs = render_params(params_with_hints, lambda p, h: format_param(
        p, h, ctx, raw_ann_override=raw_anns.get(raw_key(p)),
    ))

    ret_str = ""
    if sym.ast_info and sym.ast_info.raw_return_annotation:
        ret_str = return_text(sym.ast_info.raw_return_annotation, ctx)
    elif hints:
        ret_str = annotation_to_str(hints.get("return", inspect.Parameter.empty), ctx)
    ret_part = f" -> {ret_str}" if ret_str else ""

    lines = _variant_decorators(sym, ctx)
    doc = sym.ast_info.docstring if sym.ast_info is not None and ctx.config.include_docstrings else None
    body = docstring_block(doc, "    ") if doc else "..."
    lines.extend(format_def("", keyword, generic_name(sym.name, sym.ast_info, ctx), param_strs, ret_part, len(param_strs),
                            body))
    return "\n".join(lines)


def _variant_decorators(sym: FunctionSymbol, ctx: StubContext) -> list[str]:
    """``@overload`` plus the variant's own decorators a function stub keeps (``@dataclass_transform()``,
    ``@deprecated(...)``), in source order."""
    overload = overload_decorator(ctx)
    lines: list[str] = []
    for text in sym.ast_info.decorators if sym.ast_info is not None else []:
        kept = stub_decorator(text)
        if kept is not None and decorator_base_name(kept) in FUNCTION_SOURCE_DECORATORS | {"overload"}:
            lines.append(overload if kept == "overload" else f"@{kept}")
    lines = lines if overload in lines else [overload, *lines]
    ignore = sym.ast_info.decorator_type_ignore if sym.ast_info is not None else None
    if ignore:
        lines[0] += f"  {ignore}"  # type checkers report an overload on its first decorator line
    return [bind_written_name(line, ctx) for line in lines]
