"""
Extension methods: methods that extensions add to core classes (stores, session).

Core classes inherit ``ExtensionMethods``. When an attribute is missing, it is looked up in
the ``flowbook.methods`` entry point group (entry point name == method name) and bound to the
instance. This keeps optional-dependency APIs (e.g. ``put_df`` / ``get_df`` with pandas) out
of core while staying available on the same objects when the extension is installed.

An entry point whose import fails (missing optional dependency) raises AttributeError with a
hint, so ``hasattr`` / ``getattr(obj, name, None)`` behave as "not available".
"""

from __future__ import annotations

import importlib.metadata
import types
from collections.abc import Callable
from typing import Any

ENTRY_POINT_GROUP_METHODS = "flowbook.methods"

_cache: dict[str, Callable[..., Any] | None] = {}
_errors: dict[str, str] = {}


def _resolve(name: str) -> Callable[..., Any] | None:
    if name in _cache:
        return _cache[name]
    fn: Callable[..., Any] | None = None
    for ep in importlib.metadata.entry_points(group=ENTRY_POINT_GROUP_METHODS, name=name):
        try:
            loaded = ep.load()
        except ImportError as e:
            _errors[name] = f"{ep.value} needs an optional dependency ({e})"
            continue
        if callable(loaded):
            fn = loaded
            break
    _cache[name] = fn
    return fn


class ExtensionMethods:
    """Mixin: resolve unknown public attributes from the ``flowbook.methods`` entry points."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        fn = _resolve(name)
        if fn is None:
            msg = f"{type(self).__name__!r} object has no attribute {name!r}"
            if name in _errors:
                msg += f"; {_errors[name]}"
            raise AttributeError(msg)
        return types.MethodType(fn, self)
