"""XML helpers; ``ET`` is a module alias this module binds."""
import xml.etree.ElementTree as ET


def parse(text: str) -> ET.Element:
    """Parse *text* into an element."""
    return ET.fromstring(text)
