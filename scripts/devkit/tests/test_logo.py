"""``logo`` renders every asset against the installed svgwriter."""
import struct

import pytest

svgwriter = pytest.importorskip("svgwriter")

from devkit import logo  # noqa: E402


def _png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def _logo(**_: object):
    return svgwriter.Document(16, 16)


def _wide(**_: object):
    return svgwriter.Document(32, 16)


def test_render_writes_square_pngs_of_each_size():
    files = logo.render(_logo, {}, [32, 64], formats=("svg", "png", "favicon"))
    assert _png_size(files[f"{logo.STEM}-32.png"]) == (32, 32)
    assert _png_size(files[f"{logo.STEM}-64.png"]) == (64, 64)
    assert _png_size(files["apple-touch-icon.png"]) == (logo.APPLE_TOUCH_SIZE,) * 2


@pytest.mark.parametrize("preset", sorted(logo.PLATFORMS))
def test_platform_presets_render(preset):
    files = logo.render_presets(_logo, [preset])
    assert files and all(_png_size(b)[0] == _png_size(b)[1] for n, b in files.items() if n.endswith(".png"))


def test_icons_stay_square_for_a_wide_logo():
    files = logo.render(_wide, {}, [32], formats=("png", "favicon"))
    files.update(logo.render_presets(_wide, sorted(logo.PLATFORMS)))
    pngs = {n: _png_size(b) for n, b in files.items() if n.endswith(".png")}
    assert pngs and all(w == h for w, h in pngs.values())
