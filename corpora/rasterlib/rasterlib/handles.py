"""An alias of a private compiled class whose ``tp_name`` leaves out the package (numba's
``MemInfo = _nrt._MemInfo``): its ``__module__`` is ``_geometry``, which nothing imports."""
from rasterlib import _geometry as _geo

GeometryHandle = _geo._Handle
