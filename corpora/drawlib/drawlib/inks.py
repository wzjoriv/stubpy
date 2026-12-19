"""Brushes whose constructors forward ``**kwargs``: parameter descriptions follow them into the stubs."""
from __future__ import annotations


class Brush:
    """A brush.

    Parameters
    ----------
    color : str
        Paint colour, as a CSS name.
    width : int
        Stroke width in pixels.
    """

    def __init__(self, color: str = "black", width: float = 1.0) -> None:
        self.color = color
        self.width = width


class SoftBrush(Brush):
    def __init__(self, softness: float = 0.5, **kwargs) -> None:
        """A brush with blurred edges.

        Parameters
        ----------
        softness : float
            Edge blur, from 0 to 1.
        **kwargs
            Passed to :class:`Brush`.
        """
        super().__init__(**kwargs)


class Pen:
    def __init__(self, nib: str = "fine", ink: str = "blue") -> None:
        """A pen.

        Args:
            nib (str): Nib shape.
            ink (str): Ink colour.
        """


class FountainPen(Pen):
    def __init__(self, flow: int = 1, **kwargs) -> None:
        """A pen with an ink reservoir.

        Args:
            flow (int): Ink flow level.
        """
        super().__init__(**kwargs)


class Marker:
    def __init__(self, tip: float = 2.0, scented: bool = False) -> None:
        """A marker.

        :param tip: Tip size in millimetres.
        :type tip: float
        :param scented: Whether the ink smells.
        """


class Highlighter(Marker):
    def __init__(self, glow: bool = True, **kwargs) -> None:
        """A see-through marker.

        :param glow: Fluorescent ink.
        """
        super().__init__(**kwargs)


class Crayon(Brush):
    def __init__(self, wax: str = "soft", **kwargs) -> None:
        """A wax crayon.

        Args:
            wax (str): Wax hardness.
        """
        super().__init__(**kwargs)


class Charcoal(Brush):
    def __init__(self, grain: int = 3, **kwargs) -> None:
        """A charcoal stick.

        Parameters
        ----------
        grain : int
            Grain size.
        color : str
            Always a shade of grey here.
        """
        super().__init__(**kwargs)


class Stick(Charcoal):
    def __init__(self, length: float = 10.0, **kwargs) -> None:
        """A charcoal stick of a given length.

        Parameters
        ----------
        length : float
            Length in centimetres.
        """
        super().__init__(**kwargs)


class Spray(Brush):
    def __init__(self, pressure: int = 2, **kwargs) -> None:
        """A spray can.

        Args:
            pressure (int): Nozzle pressure.
        :param pressure: Also documented as a field.
        """
        super().__init__(**kwargs)


class Sponge(Brush):
    def __init__(self, holes: int = 9, **kwargs) -> None:
        """A sponge.

        Args:
            holes (int): Hole count.
          badly: Indented entry.
        """
        super().__init__(**kwargs)


class Stamp:
    def __init__(self, a0: int = 0, a1: int = 0, a2: int = 0, a3: int = 0, a4: int = 0, a5: int = 0,
                 a6: int = 0, a7: int = 0, a8: int = 0, a9: int = 0, b0: int = 0, b1: int = 0, b2: int = 0,
                 b3: int = 0, b4: int = 0, b5: int = 0) -> None:
        """A stamp with many settings.

        Parameters
        ----------
        a0, a1, a2, a3, a4, a5, a6, a7, a8, a9 : int
            Pattern rows.
        b0, b1, b2, b3, b4, b5 : int
            Pattern columns.
        """


class RollerStamp(Stamp):
    def __init__(self, speed: int = 1, **kwargs) -> None:
        """A rolling stamp.

        Parameters
        ----------
        speed : int
            Rolling speed.
        """
        super().__init__(**kwargs)
