"""Feature flags read from an optional accelerator, typed by the builtin that converts them."""
try:
    from drawlib_simd import LANES, VERSION  # an optional extension, absent here
except ImportError:
    LANES, VERSION = 0, ""

HAVE_SIMD = bool(LANES)
LANE_COUNT = int(LANES)
SIMD_VERSION = str(VERSION)
