"""Binds ``_host`` to one backend per flag, as psutil binds ``_psplatform``; the stub imports the one that ran."""
from ._hostflags import PRIMARY, SECONDARY

__all__ = ["CHANNEL"]

if PRIMARY:
    from . import _host_primary as _host
elif SECONDARY:
    from . import _host_secondary as _host

CHANNEL = _host.CHANNEL
