"""Classes registered at import time into a literal ``__all__`` (numpy.dtypes from C): they exist only at run time."""
__all__ = ["make_channel"]


def make_channel(name: str) -> object:
    return globals()[name]()


def _register(name: str) -> None:
    globals()[name] = type(name, (), {"__module__": __name__})
    __all__.append(name)


for _name in ("RedChannel", "BlueChannel"):
    _register(_name)
