from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

# ---- JSON typing ----
JsonPrimitive = str | int | float | bool | None
JsonValue = JsonPrimitive | list["JsonValue"] | dict[str, "JsonValue"]

# Kept for backward compatibility of imports; core no longer types DataFrames.
DataFrameAny = Any


class ArtifactNotFound(KeyError):
    """Raised when an artifact key does not exist in store."""


@runtime_checkable
class ArtifactsStore(Protocol):
    """Use get_dict(key) when the artifact is a dict (e.g. inspect result, plan).
    Use get(key) for other JsonValue (primitives, lists).

    Core covers JSON and bytes. Other kinds (e.g. pandas DataFrame via ``put_df`` /
    ``get_df``) are provided by extensions; see flowbook.core.extension_methods and
    flowbook.core.artifacts.serializers."""

    def put(self, key: str, value: JsonValue, **kwargs: Any) -> str: ...
    def get(self, key: str) -> JsonValue: ...
    def list(self, prefix: str | None = None) -> list[str]: ...

    def get_dict(self, key: str) -> dict[str, Any]: ...

    def put_bytes(self, key: str, data: bytes, **kwargs: Any) -> str: ...
    def get_bytes(self, key: str) -> bytes: ...

    def get_any(self, key: str) -> Any: ...
