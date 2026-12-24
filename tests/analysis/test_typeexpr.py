"""Tests for stubpy.analysis.typeexpr: annotation text read as a type expression."""
import pytest

from stubpy.analysis.typeexpr import admits_none, is_type_expression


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


@pytest.mark.parametrize("text", [
    "int | None", "None", "Optional[str]", "typing.Optional[str]", "Union[int, None]", "Any", "object",
    "Incomplete", "Annotated[int | None, 'meta']", '"Node | None"', "not valid (",
])
def test_admits_none(text):
    assert admits_none(text)


@pytest.mark.parametrize("text", ["int", "ParserRuleContext", "list[None]", "Union[int, str]", "Callable[[], None]"])
def test_does_not_admit_none(text):
    assert not admits_none(text)
