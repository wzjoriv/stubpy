"""A class whose ``__module__`` is a package that gets it back from the module using it (numpy: ``generic`` is
``numpy.generic``; ``numpy`` takes it from ``_core``, whose ``numeric`` star-imports ``numerictypes``)."""
from .kinds import *  # noqa: F403
from .kinds import __all__
