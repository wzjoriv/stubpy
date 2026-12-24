"""Pickle hooks whose return value Python ignores (dask's Task and NestedContainer ``__setstate__``)."""


class Node:
    __slots__ = ("args",)

    def __init__(self, *args):
        self.args = args

    def __getstate__(self):
        return self.args

    def __setstate__(self, state):
        self.args = state


class Container(Node):
    __slots__ = ()

    def __setstate__(self, state):
        super().__setstate__(state)
        return self
