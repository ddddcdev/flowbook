"""
Named database connections injected into runs (see docs/adr/ADR-DATABASES.md).

Core defines the protocol only; implementations live in extensions (e.g. sqlalchemy).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

# A statement is (sql, params). params uses named binds (:name).
Statement = tuple[str, Mapping[str, Any] | None]


class DatabaseNotConfigured(KeyError):
    """Raised when a step asks for a database name the engine was not given."""


@runtime_checkable
class Database(Protocol):
    def query(self, sql: str, params: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
        """Run a read query and return rows as dicts."""
        ...

    def execute(self, statements: Sequence[Statement]) -> int:
        """Run statements in one transaction. Return the total rowcount."""
        ...


@dataclass
class Databases:
    """Name -> Database. Empty by default so plans without databases are unaffected."""

    dbs: dict[str, Database] = field(default_factory=dict)

    def get(self, name: str) -> Database:
        try:
            return self.dbs[name]
        except KeyError:
            configured = sorted(self.dbs.keys())
            raise DatabaseNotConfigured(
                f"database {name!r} is not configured (configured: {configured})"
            ) from None

    def names(self) -> list[str]:
        return sorted(self.dbs.keys())
