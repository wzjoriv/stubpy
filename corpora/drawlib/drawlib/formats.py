"""A registry instance whose bound methods the module re-exports as functions (svgwriter's formats)."""


class Format:
    pass


class _Registry:
    def get(self, name: str) -> Format:
        return Format()

    def list(self, kind: str | None = None) -> list[str]:
        return []


_FORMATS = _Registry()
list = _FORMATS.list  # noqa: A001
get = _FORMATS.get
