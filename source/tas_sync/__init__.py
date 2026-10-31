"""Deprecated alias for the ``apiripple`` package (renamed in A1, plan v4 BR-15).

``import tas_sync.x`` resolves to the same module object as ``apiripple.x``, so
there is no duplicated state. This shim is removed at 2.0.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys
import warnings

import apiripple

warnings.warn(
    "The 'tas_sync' package was renamed to 'apiripple'; update your imports. "
    "The alias is removed in 2.0.",
    DeprecationWarning,
    stacklevel=2,
)


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, target: str) -> None:
        self._target = target

    def create_module(self, spec):
        return importlib.import_module(self._target)

    def exec_module(self, module) -> None:
        return None


class _AliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith("tas_sync."):
            return None
        real = "apiripple." + fullname[len("tas_sync.") :]
        if importlib.util.find_spec(real) is None:
            return None
        return importlib.util.spec_from_loader(fullname, _AliasLoader(real))


sys.meta_path.insert(0, _AliasFinder())
sys.modules[__name__] = apiripple
