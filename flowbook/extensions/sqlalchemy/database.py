"""
SqlAlchemyDatabase: Database backed by a SQLAlchemy engine (SQLite, Postgres, ...).

Statements use text() with named binds (:name). execute() runs all statements in one
transaction. SQLite connections enable foreign keys.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine as SaEngine

from flowbook.core.databases.store import Statement


def _enable_sqlite_foreign_keys(dbapi_conn: Any, _record: Any) -> None:
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


class SqlAlchemyDatabase:
    def __init__(self, url_or_engine: str | SaEngine) -> None:
        if isinstance(url_or_engine, str):
            self._engine = create_engine(url_or_engine)
        else:
            self._engine = url_or_engine
        if self._engine.dialect.name == "sqlite":
            event.listen(self._engine, "connect", _enable_sqlite_foreign_keys)

    @property
    def engine(self) -> SaEngine:
        return self._engine

    def query(self, sql: str, params: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
        with self._engine.connect() as conn:
            result = conn.execute(text(sql), dict(params or {}))
            return [dict(row._mapping) for row in result]

    def execute(self, statements: Sequence[Statement]) -> int:
        total = 0
        with self._engine.begin() as conn:
            for sql, params in statements:
                result = conn.execute(text(sql), dict(params or {}))
                if result.rowcount is not None and result.rowcount > 0:
                    total += result.rowcount
        return total
