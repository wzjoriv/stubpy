"""Reads stdin at import, as an interactive setup script would; stubpy gives it end-of-file."""
from __future__ import annotations

try:
    ANSWER: str = input()
except EOFError:
    ANSWER = "default"


def answer() -> str:
    return ANSWER
