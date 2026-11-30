"""Replaces itself with a compiled module on import (polars' ``_plr``): importers get ``_geometry``."""
import sys

from . import _geometry

sys.modules[__name__] = _geometry
