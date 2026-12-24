# rasterlib (stubpy corpus)

A small set of compiled raster primitives, one per binding style, kept as
real-world input for stubpy's compiled-module tests
(`tests/compiled/test_rasterlib.py`) and `python scripts/dev.py stubpy raster`.

| Module | Binding style |
|---|---|
| `_scanline.c` | CPython C API (`__text_signature__`, a docstring-only signature, getset, buffer protocol) |
| `_geometry.c` | CPython C API without signature docstrings (`PyArg_ParseTuple`, `kwlist`, `METH_O`, `METH_NOARGS`, members, getsets; a `tp_name` without the package, aliased in `handles.py`) |
| `_codec.pyx` | Cython with `embedsignature` (cpdef enums, cdef class, exception) |
| `_pattern.pyx` | Cython without `embedsignature` |
| `_filters.cpp` | pybind11 (overloads, `py::enum_`, properties, keyword-only) |
| `_composite.cpp` | nanobind (`nb::ndarray`, `kw_only`, enums) |
| `_jit.py` | numba, with numpy fallbacks |
| `raster/levels.py` | pure Python wrappers that forward `**kwargs` to third-party callables (`numpy.clip`, `numpy.asarray`, the `numpy.multiply` ufunc) |
| `plugins/` | a subpackage whose `__init__.py` imports a missing optional dependency (`rasterlib_gpu`), next to a pure sibling module (`gamma.py`) |
| `kernels/` | a package whose `__init__.py` Cython compiles (as mypyc does), holding its plain submodule `box.py` as an attribute |
| `hand/_geometry.pyi` | a hand-written stub the tests put beside the built `_geometry`: a `@type_check_only` Protocol only it declares, and signatures the binding does not state |
| `in_place/_pattern.py` | `_pattern.pyx` in Cython's pure Python mode; it fails as plain Python on a `cython.cimports` line (as pyzmq's `_zmq.py` does) |

`raster/` and `filters/` are a thin Python layer that subclasses the compiled
classes and forwards `**kwargs` into them. numpy is the only dependency.

```bash
python setup.py build_ext --inplace     # OpenMP is optional; RASTERLIB_NO_OPENMP=1 skips it
python -m pytest -q
```

Or, from the repository root: `python scripts/dev.py corpora rasterlib build`.

`plugins/` is a broken parent on purpose: importing it always raises, so stubpy falls back to source analysis
for it and its siblings. Multi-platform builds are not stored in the repository: the tests copy `_pattern.pyx`
and the built module into a temporary package, add placeholder files for other platforms and ABIs, and check
that only the running interpreter's build is stubbed (`tests/compiled/test_corpus_additions.py`).
The same tests put `in_place/_pattern.py` next to the built `_pattern`, as an in-place build leaves it, and check
that the stub keeps only the members the source writes, not the ones Cython adds (`__reduce_cython__`).
