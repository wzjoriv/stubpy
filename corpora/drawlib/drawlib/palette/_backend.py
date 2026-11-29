"""Picks a backend at import time, so its source does not show the API; the package ships _backend.pyi."""
import importlib

_impl = importlib.import_module("json")
