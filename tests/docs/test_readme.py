"""The README's example prints what stubpy writes, and its documentation links name real pages."""
from __future__ import annotations

import re
from pathlib import Path

import stubpy

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
DOCS = "https://wzjoriv.github.io/stubpy/stable/"


def test_example_output_is_what_stubpy_writes(tmp_path):
    example = README[README.index("## Example"):README.index("## Install")]
    source, stub = re.findall(r"^```python\n(.*?)^```$", example, re.M | re.S)
    (tmp_path / "shapes.py").write_text(source, encoding="utf-8")
    assert stubpy.render(tmp_path / "shapes.py").text.strip() == stub.strip()


def test_documentation_links_name_pages():
    pages = set(re.findall(re.escape(DOCS) + r"([\w/.-]+)\.html", README))
    assert pages
    missing = []
    for page in sorted(pages):
        if page.startswith("tutorial/"):
            found = (ROOT / page.removesuffix("index") / "README.md").is_file()
        else:
            found = (ROOT / "docs" / f"{page}.rst").is_file()
        if not found:
            missing.append(page)
    assert not missing
