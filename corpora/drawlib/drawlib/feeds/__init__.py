"""Feeds, gathered from their modules by star imports."""
from drawlib.feeds.sources import *
from drawlib.feeds.readers import *
from . import readers as feed_readers  # a submodule under another name (sqlalchemy.orm: mapper as mapperlib)
