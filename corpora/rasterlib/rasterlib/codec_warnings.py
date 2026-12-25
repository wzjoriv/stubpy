"""Re-exports ``_codec``'s warning, whose ``__module__`` names this module (shapely's ``lib.ShapelyError``)."""
from rasterlib._codec import CodecWarning


class LossyWarning(CodecWarning):
    """Warned when a lossy setting drops detail."""
