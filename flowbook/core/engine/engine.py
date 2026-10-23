from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from flowbook.core.artifacts.store import ArtifactsStore
from flowbook.core.configs.null_store import NullConfigStore
from flowbook.core.configs.store import ConfigStore
from flowbook.core.databases.store import Databases
from flowbook.core.engine.session import RunSession
from flowbook.core.logging import get_logger
from flowbook.core.registry.registry import Registry
from flowbook.core.runtime.default_store import DefaultRunStore
from flowbook.core.runtime.run_id import new_run_id

logger = get_logger(__name__)


@dataclass(frozen=True)
class Engine:
    store: ArtifactsStore
    registry: Registry
    config_store: ConfigStore | None = None
    meta: dict[str, Any] | None = None
    databases: Databases | None = None

    def create_run(
        self,
        run_id: str | None = None,
        entity_key: str = "default",
        entity_keys: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> RunSession:
        run_id = run_id or new_run_id()
        logger.info(
            "run started",
            extra={"run_id": run_id, "entity_key": entity_key},
        )
        # Ensure runs row exists (for Postgres) so runs table is populated
        upsert_run = getattr(self.store, "upsert_run", None)
        if callable(upsert_run):
            upsert_run(run_id, "running")
        config_store = self.config_store or NullConfigStore()
        run_store = DefaultRunStore(
            artifacts=self.store,
            configs=config_store,
            databases=self.databases or Databases(),
        )
        run_meta = meta if meta is not None else (self.meta or {})
        return RunSession(
            run_id=run_id,
            entity_key=entity_key,
            store=run_store,
            registry=self.registry,
            meta=run_meta,
        )
