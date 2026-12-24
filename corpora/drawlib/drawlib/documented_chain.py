"""Forwarded parameters typed only by docstrings along a super() chain."""


class Stroke:
    def __init__(self, width=1, *, cap=None):
        """A stroke.

        Parameters
        ----------
        width : int
            Width in pixels.
        cap : str
            Line cap name.
        """
        self.width = width


class Dashed(Stroke):
    def __init__(self, **kwargs):
        """A dashed stroke.

        Parameters
        ----------
        width : float
            Width in pixels, fractional.
        """
        super().__init__(**kwargs)


class Dotted(Dashed):
    def __init__(self, gap=2, **kwargs):
        """A dotted stroke.

        Parameters
        ----------
        gap : int
            Gap between dots.
        """
        super().__init__(**kwargs)
