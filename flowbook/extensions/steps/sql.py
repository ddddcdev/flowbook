"""
SQL steps against databases injected into the engine (see docs/adr/ADR-DATABASES.md).

The database is chosen by name (`db`); connection details never appear in plans.
Every call is recorded in `_lineage` and ends up in results.meta["lineage"].
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from flowbook.core.databases.store import Statement
from flowbook.core.registry.base_op import BaseInputs, BaseOp, BaseOutputs
from flowbook.core.registry.step_decorator import register_from_steps, step
from flowbook.core.runtime.store import RunStore
from flowbook.core.table import infer_column_type, make_table

try:  # DataFrame variant needs pandas; the rest of the SQL steps do not.
    from flowbook.extensions.steps._types import DataFrame

    _HAS_PANDAS = True
except ModuleNotFoundError:  # minimal install
    _HAS_PANDAS = False


def _json_value(value: Any) -> Any:
    """Normalise a DB value to JSON (money stays exact: integral Decimal -> int, else str)."""
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else str(value)
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, bytes | bytearray | memoryview):
        raise TypeError("bytes column values are not supported by SQL steps")
    return str(value)


def _json_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: _json_value(v) for k, v in row.items()} for row in rows]


@step("sql_query")
class SqlQueryOp(BaseOp):
    """Run a read query on a named database. Returns rows as a JSON list of dicts."""

    class Inputs(BaseInputs):
        db: str
        sql: str
        params: dict[str, Any] | None = None

    class Outputs(BaseOutputs):
        rows: list[dict[str, Any]]
        row_count: int

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        rows = _json_rows(store.databases.get(inp.db).query(inp.sql, inp.params))
        out = self.Outputs(rows=rows, row_count=len(rows)).model_dump(mode="python")
        out["_lineage"] = [
            {
                "db": inp.db,
                "op": "query",
                "sql": inp.sql,
                "params": inp.params or {},
                "row_count": len(rows),
            }
        ]
        return out


@step("sql_query_table")
class SqlQueryTableOp(BaseOp):
    """Run a read query on a named database. Returns a flowbook table (no pandas needed)."""

    class Inputs(BaseInputs):
        db: str
        sql: str
        params: dict[str, Any] | None = None
        primary_key: list[str] = []
        name: str | None = None

    class Outputs(BaseOutputs):
        table: dict[str, Any]

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        rows = _json_rows(store.databases.get(inp.db).query(inp.sql, inp.params))
        names = list(rows[0].keys()) if rows else []
        cols = [{"name": n, "type": infer_column_type([r.get(n) for r in rows])} for n in names]
        table = make_table(cols, rows, primary_key=inp.primary_key, name=inp.name, encode=False)
        out = self.Outputs(table=table).model_dump(mode="python")
        out["_lineage"] = [
            {
                "db": inp.db,
                "op": "query",
                "sql": inp.sql,
                "params": inp.params or {},
                "row_count": len(rows),
            }
        ]
        return out


if _HAS_PANDAS:

    @step("sql_query_df")
    class SqlQueryDfOp(BaseOp):
        """Run a read query on a named database. Returns a DataFrame."""

        class Inputs(BaseInputs):
            db: str
            sql: str
            params: dict[str, Any] | None = None

        class Outputs(BaseOutputs):
            model_config = ConfigDict(arbitrary_types_allowed=True)
            df: DataFrame

        def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
            import pandas as pd

            inp = self.Inputs.model_validate(inputs)
            rows = _json_rows(store.databases.get(inp.db).query(inp.sql, inp.params))
            out = self.Outputs(df=pd.DataFrame(rows)).model_dump(mode="python")
            out["_lineage"] = [
                {
                    "db": inp.db,
                    "op": "query",
                    "sql": inp.sql,
                    "params": inp.params or {},
                    "row_count": len(rows),
                }
            ]
            return out


class SqlStatement(BaseModel):
    sql: str
    params: dict[str, Any] | None = None


@step("sql_execute")
class SqlExecuteOp(BaseOp):
    """Run write statements on a named database in one transaction. Give `sql` (+ `params`)
    or `statements` (list of {sql, params}). Returns the total rowcount."""

    class Inputs(BaseInputs):
        db: str
        sql: str | None = None
        params: dict[str, Any] | None = None
        statements: list[SqlStatement] | None = None

        @model_validator(mode="after")
        def _one_of_sql_or_statements(self) -> SqlExecuteOp.Inputs:
            if (self.sql is None) == (self.statements is None):
                raise ValueError("give exactly one of 'sql' or 'statements'")
            if self.statements is not None and self.params is not None:
                raise ValueError("'params' goes inside each statement when using 'statements'")
            return self

    class Outputs(BaseOutputs):
        rowcount: int

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        if inp.statements is not None:
            stmts: list[Statement] = [(s.sql, s.params) for s in inp.statements]
        else:
            assert inp.sql is not None
            stmts = [(inp.sql, inp.params)]
        rowcount = store.databases.get(inp.db).execute(stmts)
        out = self.Outputs(rowcount=rowcount).model_dump(mode="python")
        out["_lineage"] = [
            {
                "db": inp.db,
                "op": "execute",
                "statements": [{"sql": sql, "params": dict(p or {})} for sql, p in stmts],
                "rowcount": rowcount,
            }
        ]
        return out


register = register_from_steps()
