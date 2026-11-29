# Test corpora

Two small projects that stubpy's tests and docs use as real-world input. Neither is a product: they are
trimmed to the constructs stubpy needs.

| Project | What it is | What it exercises in stubpy |
|---|---|---|
| [`drawlib/`](drawlib/) | About 40 pure-Python modules: elements, path data, transforms, colors, a writer. Stdlib only. | Deep `**kwargs` chains through cooperative mixins, `cls(**kwargs)` factories, registry dispatch, `open()` and template forwarding, `#` inside string defaults, hidden and non-identifier files, import-policy fallbacks, shortcut methods with local imports, overloads with reflected and in-place operators, Generic / ParamSpec / Concatenate, Protocols, ABCs, dataclasses (`InitVar`, `kw_only`), NamedTuple, TypedDict, enum flavours, descriptors, `__init_subclass__` keywords, `functools.partial` / `lru_cache` / `singledispatch`, module `__getattr__`, async helpers, version-guarded PEP 695, an optional skia import, runtime state that raises when inspected (lazy settings, context proxies), a module that raises a `BaseException` at import, keyword-named slots and `kwargs` keys. |
| [`rasterlib/`](rasterlib/) | Five native modules (one per binding style) plus a numba module, a thin Python layer and a deliberately broken `plugins` subpackage. numpy is the only dependency. | Compiled modules: CPython C API (`__text_signature__`, getset, buffer protocol, a type and function named after the pure-Python parent that imports them back, a type with its own `__class_getitem__`), Cython with and without `embedsignature`, pybind11 (overloads, per-dtype `py::array_t` overloads, `py::enum_`, properties), nanobind (`nb::ndarray`, `kw_only`), numba, Python subclasses of compiled classes, `**kwargs` forwarded into compiled callables (including third-party numpy ones), a parent package that fails to import, and several platform builds beside one `.pyx`. |

`rasterlib` has its own tests and a build step; `drawlib` is exercised only through stubpy's tests:

```bash
python scripts/dev.py corpora rasterlib build        # build the native modules in place
cd corpora/rasterlib && python -m pytest -q
python scripts/dev.py stubpy corpus                  # stub the drawlib corpus and list what changed
python scripts/dev.py stubpy raster                  # stub rasterlib, compiled modules included
```
