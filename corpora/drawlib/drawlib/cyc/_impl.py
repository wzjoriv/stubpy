"""Where the class is defined (numpy's ``_multiarray_umath``); it reports the package as its module."""


class Base:
    def size(self) -> int:
        return 0


Base.__module__ = "drawlib.cyc"
registry = {"Base": Base}
