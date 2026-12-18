"""
Harvest one class definition into a :class:`ClassInfo`.
"""
from __future__ import annotations

import ast
import dataclasses
import re

from stubpy._constants import FIELDS_PREFIX
from stubpy.analysis._constants import CLASS_TABLE_PREFIX
from stubpy.analysis.astutil import is_version_test, taken_branches, taken_index, version_chain

from ._functions import harvest_function_node
from ._hints import HintNames, split_hints
from ._instance import instance_attributes, slot_names
from ._literals import infer_type_from_literal
from ._nodes import type_params, unparse
from ._part_models import VersionBlock
from .models import ClassInfo, VariableInfo


def harvest_class(node: ast.ClassDef, hint_names: HintNames, version_branches: bool = False) -> ClassInfo:
    """Build a :class:`ClassInfo` from the methods, attributes and classes in the class body.

    With *version_branches*, every branch of a version ``if`` is harvested
    and its members tagged with their ``branch``; otherwise only the taken one.
    """
    bases = [unparse(b) or "" for b in node.bases]
    bases += [f"{kw.arg}={unparse(kw.value)}" for kw in node.keywords if kw.arg]
    decorator_nodes, hints = split_hints(node.decorator_list, hint_names)
    info = ClassInfo(
        name=node.name,
        lineno=node.lineno,
        bases=[b for b in bases if b],
        decorators=[d for d in (unparse(d) for d in decorator_nodes) if d],
        hint_ignore=hints.ignore,
        type_params=type_params(node),
        docstring=ast.get_docstring(node, clean=False),
    )
    _harvest_body(node.body, info, hint_names, version_branches)
    info.instance_attributes = instance_attributes(node)
    info.slots = slot_names(node)
    _retarget_attribute_calls(info)
    _resolve_class_tables(info)
    return info


def _resolve_class_tables(info: ClassInfo) -> None:
    """Point a method's ``cls.table[kind](...)`` dispatch at the class-level dict (or module name) it reads."""
    values = {a.name: a.value_repr for a in info.attributes}
    for method in info.methods:
        dispatch = method.dispatch
        if dispatch is None or not (dispatch.table or "").startswith(CLASS_TABLE_PREFIX):
            continue
        source = values.get(dispatch.table[len(CLASS_TABLE_PREFIX):]) if "staticmethod" not in method.decorators             else None
        node = ast.parse(source, mode="eval").body if source else None
        if isinstance(node, ast.Name):
            method.dispatch = dataclasses.replace(dispatch, table=node.id)
        elif isinstance(node, ast.Dict) and all(
                isinstance(k, (ast.Constant, ast.Attribute)) and isinstance(v, (ast.Name, ast.Attribute))
                for k, v in zip(node.keys, node.values, strict=True)):
            cases = tuple(((ast.unparse(k),), (ast.unparse(v),), dispatch.returned)
                          for k, v in zip(node.keys, node.values, strict=True))
            method.dispatch = dataclasses.replace(
                dispatch, table=None, cases=cases, callees=frozenset(c for _, cs, _ in cases for c in cs))
        else:
            method.dispatch = None


def _retarget_attribute_calls(info: ClassInfo) -> None:
    """Rename ``self.attr.m`` call targets to ``<attr's type>.m`` when the attribute has a plain class type."""
    types = {a.name: a.annotation_str for a in [*info.attributes, *info.instance_attributes]
             if a.annotation_str and _DOTTED.fullmatch(a.annotation_str)}
    for method in info.methods:
        names = {t for t in [*method.kwargs_forwarded_to, *method.args_forwarded_to] if t.startswith("self.")}
        mapping = {t: f"{types[t.split('.')[1]]}.{t.split('.')[2]}" for t in names if t.split(".")[1] in types}
        if FIELDS_PREFIX + "self" in method.kwargs_forwarded_to:
            mapping[FIELDS_PREFIX + "self"] = FIELDS_PREFIX + info.name
        if not mapping:
            continue
        method.kwargs_forwarded_to = [mapping.get(t, t) for t in method.kwargs_forwarded_to]
        method.args_forwarded_to = [mapping.get(t, t) for t in method.args_forwarded_to]
        method.kwargs_positional_skips = {mapping.get(k, k): v for k, v in method.kwargs_positional_skips.items()}
        method.kwargs_explicit_names = {mapping.get(k, k): v for k, v in method.kwargs_explicit_names.items()}
        method.kwargs_unknown_starred = {mapping.get(k, k) for k in method.kwargs_unknown_starred}


_DOTTED = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*")


def _harvest_body(body: list[ast.stmt], info: ClassInfo, hint_names: HintNames, branches: bool) -> None:
    """Add the definitions in a class *body* to *info*, following statically known ``if`` branches."""
    for child in body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info.methods.append(harvest_function_node(child, hint_names, method=True))
        elif isinstance(child, ast.ClassDef):
            info.classes.append(harvest_class(child, hint_names, branches))
        elif isinstance(child, ast.If) and branches and is_version_test(child.test):
            _harvest_block(child, info, hint_names)
        elif isinstance(child, ast.If):
            _harvest_body(taken_branches(child), info, hint_names, branches)
        elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
            info.attributes.append(VariableInfo(
                name=child.target.id,
                lineno=child.lineno,
                annotation_str=unparse(child.annotation),
                value_repr=unparse(child.value) if child.value else None,
            ))
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                if isinstance(target, ast.Name):
                    info.attributes.append(VariableInfo(
                        name=target.id,
                        lineno=child.lineno,
                        value_repr=unparse(child.value),
                        inferred_type_str=infer_type_from_literal(child.value),
                    ))


def _harvest_block(node: ast.If, info: ClassInfo, hint_names: HintNames) -> None:
    """Harvest every branch of a version ``if`` in a class body, tagging the members with their branch."""
    chain = version_chain(node)
    block = VersionBlock(node.lineno, [unparse(t) for t, _ in chain], taken_index([t for t, _ in chain]))
    for index, (_, body) in enumerate(chain):
        before = (len(info.methods), len(info.attributes), len(info.classes))
        _harvest_body(body, info, hint_names, True)
        for items, start in zip((info.methods, info.attributes, info.classes), before, strict=True):
            for item in items[start:]:
                item.branch = ((block, index), *item.branch)
