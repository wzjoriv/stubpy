# stubpy tutorial

Type stubs for Python code, one short lesson at a time.

```
pip install stubpy
```

Each lesson folder holds a script, a notebook of the same name and a README that shows every step with its
output. Run a script from its folder, for example `cd tutorial/01_basics/01_first_stub && python first_stub.py`.
Lessons work in a new temporary folder, so they leave nothing behind. Each chapter ends with a project that puts
its lessons together.

Start with [1.1 Your first stub](01_basics/01_first_stub/).

## Chapters

1. [Basics](01_basics/): stub a module and a package, and see where each type comes from
2. [Forwarding](02_forwarding/): `**kwargs` and `*args` passed on to other callables
3. [Source and runtime](03_source_and_runtime/): what stubpy imports, and stubs from source alone
4. [In a project](04_in_a_project/): configuration, hand edits that survive and stale stubs in CI
5. [Advanced](05_advanced/): Cython sources, native docstrings, custom annotations and stub packages
