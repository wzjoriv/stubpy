"""Tests for stubpy.emit.typetext._syntax: which annotation text is a type expression."""
import pytest

from stubpy.emit.typetext._syntax import is_type_expression


@pytest.mark.parametrize("text", [
    "int", "dict[str, list[int]] | None", "Literal[-1, 'a']", "Callable[[int], str]", "tuple[*Ts]",
    "Annotated[int, Field(gt=0)]", "typing.Annotated[str, lambda s: s]", '"Forward(1)"', "...",
])
def test_type_expressions(text):
    assert is_type_expression(text)


@pytest.mark.parametrize("text", [
    "Validated(int)", "list[Range(0, 1)]", "int + str", "a < b", "lambda: int", "Annotated[f(), int]",
])
def test_forms_no_type_expression_has(text):
    assert not is_type_expression(text)
