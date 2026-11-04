"""
Value serializers: how a step output of a given kind is persisted to the store.

Core knows only JSON and bytes. Other kinds (e.g. pandas.DataFrame) are registered by
extensions, so core never imports optional dependencies.

Resolution order in ``persist_value``: bytes -> registered serializers (in registration
order) -> JSON.

Extensions register serializers either by calling ``register_serializer`` directly or via
the ``flowbook.serializers`` entry point group. Each entry point must resolve to a
``ValueSerializer`` (or a zero-arg callable returning one). Entry points whose import fails
(missing optional dependency) are skipped.
"""

from __future__ import annotations

import importlib.metadata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

from flowbook.core.artifacts.store import JsonValue
from flowbook.core.logging import get_logger

logger = get_logger(__name__)

ENTRY_POINT_GROUP_SERIALIZERS = "flowbook.serializers"

CONTENT_TYPE_JSON = "application/json"
CONTENT_TYPE_BYTES = "application/octet-stream"


@dataclass(frozen=True)
class ValueSerializer:
    """Persist rule for one kind of value.

    name: unique name (e.g. "dataframe").
    content_type: reported to the artifact index (e.g. "application/vnd.dataframe").
    matches: cheap predicate; must not import heavy modules for non-matching values.
    persist: (store, key, value, **kwargs) -> key.
    """

    name: str
    content_type: str
    matches: Callable[[object], bool]
    persist: Callable[..., str]


_registry: dict[str, ValueSerializer] = {}
_entry_points_loaded = False


def register_serializer(serializer: ValueSerializer) -> None:
    """Register (or replace) a serializer by name."""
    _registry[serializer.name] = serializer


def _load_entry_points() -> None:
    global _entry_points_loaded
    if _entry_points_loaded:
        return
    _entry_points_loaded = True
    from flowbook.core.table import SERIALIZER as _table  # core kind, no dependency

    _registry.setdefault(_table.name, _table)
    for ep in importlib.metadata.entry_points(group=ENTRY_POINT_GROUP_SERIALIZERS):
        try:
            obj = ep.load()
        except ImportError as e:
            logger.debug("serializer skipped (missing dependency)", extra={"entry_point": ep.name, "error": str(e)})
            continue
        if not isinstance(obj, ValueSerializer) and callable(obj):
            obj = obj()
        if isinstance(obj, ValueSerializer):
            _registry.setdefault(obj.name, obj)


def list_serializers() -> list[ValueSerializer]:
    _load_entry_points()
    return list(_registry.values())


def find_serializer(value: object) -> ValueSerializer | None:
    """Return the first registered serializer matching value, or None (JSON / bytes)."""
    if isinstance(value, (bytes, bytearray)):
        return None
    if isinstance(value, (str, int, float, bool, list)) or value is None:
        return None
    for s in list_serializers():
        if s.matches(value):
            return s
    return None


def content_type_for_value(value: object) -> str:
    if isinstance(value, (bytes, bytearray)):
        return CONTENT_TYPE_BYTES
    s = find_serializer(value)
    if s is not None:
        return s.content_type
    return CONTENT_TYPE_JSON


def persist_value(store: Any, key: str, value: object, **kwargs: Any) -> str:
    """Persist value to store by kind. Returns the content type used."""
    if isinstance(value, (bytes, bytearray)):
        store.put_bytes(key, bytes(value), **kwargs)
        return CONTENT_TYPE_BYTES
    s = find_serializer(value)
    if s is not None:
        s.persist(store, key, value, **kwargs)
        return s.content_type
    store.put(key, cast(JsonValue, value), **kwargs)
    return CONTENT_TYPE_JSON
