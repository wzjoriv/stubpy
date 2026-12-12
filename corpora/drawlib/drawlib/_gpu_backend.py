"""An optional backend that opts out at import time with a ``BaseException``, as test runners' skips do."""
from __future__ import annotations

from pathlib import Path


class BackendUnavailable(BaseException):
    """Raised at import when the GPU backend cannot run here (not an ``Exception``)."""


raise BackendUnavailable("no GPU backend on this machine")


def render(scene: object, samples: int = 4) -> bytes:
    """Render *scene* on the GPU."""
    return b""


def load(source, shader=None):
    """Load a scene; documented with NumPy-style types only.

    Parameters
    ----------
    source : Path
        Where the scene is stored.
    shader : GpuShader
        A type no statement in this module binds.

    Returns
    -------
    Path
        The cached copy.
    """
    return source


def upload(scene: "GpuScene") -> "GpuHandle":  # noqa: F821
    """Upload *scene*; neither annotation names anything this module defines or imports."""
