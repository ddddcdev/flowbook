from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from flowbook.core.artifacts.store import ArtifactsStore, JsonValue
from flowbook.core.configs.store import ConfigStore
from flowbook.core.databases.store import Databases
from flowbook.core.extension_methods import ExtensionMethods
from flowbook.core.runtime.store import RunStore


@dataclass
class DefaultRunStore(ExtensionMethods, RunStore):
    artifacts: ArtifactsStore
    configs: ConfigStore
    databases: Databases = field(default_factory=Databases)

    def put(self, key: str, value: JsonValue, **kwargs: Any) -> str:
        return self.artifacts.put(key, value, **kwargs)

    def get(self, key: str) -> JsonValue:
        return self.artifacts.get(key)

    def get_dict(self, key: str) -> dict[str, Any]:
        return self.artifacts.get_dict(key)

    def list(self, prefix: str | None = None) -> list[str]:
        return self.artifacts.list(prefix=prefix)

    def put_bytes(self, key: str, data: bytes, **kwargs: Any) -> str:
        return self.artifacts.put_bytes(key, data, **kwargs)

    def get_bytes(self, key: str) -> bytes:
        return self.artifacts.get_bytes(key)

    def put_object(self, key: str, value: object, **kwargs: Any) -> str:
        return self.artifacts.put_object(key, value, **kwargs)  # type: ignore[attr-defined]

    def get_any(self, key: str) -> Any:
        return self.artifacts.get_any(key)

    def upsert_result(
        self,
        run_id: str,
        entity_key: str,
        status: str,
        run_config_json: str | None = None,
        entity_config_json: str | None = None,
        result_artifacts: list[dict[str, str | None]] | None = None,
        meta: dict | None = None,
    ) -> None:
        """Upsert results if underlying artifacts store supports it."""
        upsert = getattr(self.artifacts, "upsert_result", None)
        if callable(upsert):
            upsert(
                run_id,
                entity_key,
                status,
                run_config_json=run_config_json,
                entity_config_json=entity_config_json,
                result_artifacts=result_artifacts,
                meta=meta,
            )
