# Project: a widget toolkit

Put the chapter together on a small GUI toolkit where almost every constructor takes `**kwargs`: a base class with
the shared options, subclasses, a factory and a hint for the one call stubpy cannot follow.

```python
import os
import tempfile
from pathlib import Path

import stubpy

os.chdir(tempfile.mkdtemp(prefix="stubpy-lesson-"))


def write(path, text):
    """Write *text* to the file *path*, making its folders first."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")
```

`Widget` holds the options every widget shares. `Label` and `Button` add their own, `Button.danger` presets one,
and `make` builds any widget by name from a registry, a call stubpy cannot trace, so it gets a hint.

```python
write("widgets.py", '''from stubpy import hint


class Widget:
    def __init__(self, *, width: int = 100, height: int = 30, visible: bool = True):
        self.width = width
        self.height = height


class Label(Widget):
    def __init__(self, text: str, *, bold: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.text = text


class Button(Label):
    def __init__(self, text: str, *, primary: bool = False, **kwargs):
        super().__init__(text, **kwargs)
        self.primary = primary

    @classmethod
    def danger(cls, text: str, **kwargs):
        return cls(text, primary=True, **kwargs)


_KINDS = {"label": Label, "button": Button}


@hint.returns("Widget")
def make(kind: str, *args, **kwargs):
    return _KINDS[kind](*args, **kwargs)
''')
```

Every constructor lists the options of the classes above it, `danger` leaves out the `primary` it sets, and
`make` keeps its arguments open but returns a `Widget`.

```python
print(stubpy.render("widgets.py").text)
```

```text
class Widget:
    width: int
    height: int

    def __init__(
        self,
        *,
        width: int = 100,
        height: int = 30,
        visible: bool = True,
    ) -> None: ...

class Label(Widget):
    text: str

    def __init__(
        self,
        text: str,
        *,
        bold: bool = False,
        width: int = 100,
        height: int = 30,
        visible: bool = True,
    ) -> None: ...

class Button(Label):
    primary: bool

    def __init__(
        self,
        text: str,
        *,
        primary: bool = False,
        bold: bool = False,
        width: int = 100,
        height: int = 30,
        visible: bool = True,
    ) -> None: ...
    @classmethod
    def danger(
        cls,
        text: str,
        *,
        bold: bool = False,
        width: int = 100,
        height: int = 30,
        visible: bool = True,
    ) -> Button: ...

def make(kind: str, *args, **kwargs) -> Widget: ...
```

Next: [Import policies](../../03_source_and_runtime/01_import_policies/)
