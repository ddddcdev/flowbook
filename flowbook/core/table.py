"""
Table: the core tabular value. Plain JSON, no third-party dependency.

Shape::

    {
      "kind": "flowbook.table",
      "name": "orders",                      # optional
      "columns": [{"name": "id", "type": "string", "nullable": false}, ...],
      "primary_key": ["id"],                 # may be empty
      "rows": [["A-1", ...], ...],           # positional, same order as columns
      "source_rows": [3, 4, ...]             # optional: 1-based source (sheet) row per row
    }

Cell encoding (JSON only):
- date / datetime: ISO 8601 strings
- decimal (SQL NUMERIC): string, to keep exact digits
- empty cell: null

Content type: ``application/vnd.flowbook.table+json``. Stored as JSON by every store.
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from typing import Any

from flowbook.core.artifacts.serializers import ValueSerializer

TABLE_KIND = "flowbook.table"
CONTENT_TYPE_TABLE = "application/vnd.flowbook.table+json"

COLUMN_TYPES = ("string", "integer", "number", "decimal", "boolean", "date", "datetime")


def is_table(value: object) -> bool:
    return isinstance(value, dict) and value.get("kind") == TABLE_KIND


def column(name: str, type: str = "string", nullable: bool = True) -> dict[str, Any]:
    if type not in COLUMN_TYPES:
        raise ValueError(f"unknown column type: {type} (allowed: {', '.join(COLUMN_TYPES)})")
    return {"name": name, "type": type, "nullable": nullable}


def _norm_columns(columns: Sequence[str | Mapping[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in columns:
        if isinstance(c, str):
            out.append(column(c))
        else:
            out.append(column(str(c["name"]), str(c.get("type", "string")), bool(c.get("nullable", True))))
    names = [c["name"] for c in out]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise ValueError(f"duplicate column names: {dup}")
    return out


def encode_cell(value: object, type: str = "string") -> Any:
    """Normalize a Python value to the JSON cell encoding for a column type."""
    if value is None:
        return None
    if isinstance(value, str) and value == "":
        return None
    if type == "string":
        if isinstance(value, _dt.datetime) and value.time() == _dt.time(0) and value.tzinfo is None:
            return value.date().isoformat()
        if isinstance(value, _dt.datetime | _dt.date):
            return value.isoformat()
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)
    if type == "decimal":
        if isinstance(value, float):
            return format(Decimal(repr(value)).normalize(), "f")
        return str(value)
    if type == "date":
        if isinstance(value, _dt.datetime):
            return value.date().isoformat()
        if isinstance(value, _dt.date):
            return value.isoformat()
        return str(value)
    if type == "datetime":
        if isinstance(value, _dt.datetime | _dt.date):
            return value.isoformat()
        return str(value)
    if type == "integer":
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, int):
            return value
        return int(str(value).strip())
    if type == "number":
        if isinstance(value, int | float) and not isinstance(value, bool):
            return value
        if isinstance(value, Decimal):
            return float(value)
        return float(str(value).strip())
    if type == "boolean":
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        if s in ("true", "1", "yes", "y", "t"):
            return True
        if s in ("false", "0", "no", "n", "f"):
            return False
        raise ValueError(f"not a boolean: {value!r}")
    return value


def infer_column_type(values: Iterable[Any]) -> str:
    """Infer a column type from Python cell values (None ignored). Mixed kinds -> string."""
    kinds: set[str] = set()
    for v in values:
        if v is None or (isinstance(v, str) and v == ""):
            continue
        if isinstance(v, bool):
            kinds.add("boolean")
        elif isinstance(v, int):
            kinds.add("integer")
        elif isinstance(v, float):
            kinds.add("number")
        elif isinstance(v, Decimal):
            kinds.add("decimal")
        elif isinstance(v, _dt.datetime):
            kinds.add("date" if v.time() == _dt.time(0) and v.tzinfo is None else "datetime")
        elif isinstance(v, _dt.date):
            kinds.add("date")
        else:
            kinds.add("string")
    if not kinds:
        return "string"
    if len(kinds) == 1:
        return kinds.pop()
    if kinds <= {"integer", "number"}:
        return "number"
    if kinds <= {"date", "datetime"}:
        return "datetime"
    return "string"


def make_table(
    columns: Sequence[str | Mapping[str, Any]],
    rows: Iterable[Sequence[Any] | Mapping[str, Any]],
    primary_key: Sequence[str] | None = None,
    name: str | None = None,
    encode: bool = True,
) -> dict[str, Any]:
    """Build a table. rows may be sequences (positional) or mappings (by column name)."""
    cols = _norm_columns(columns)
    names = [c["name"] for c in cols]
    pk = list(primary_key or [])
    missing = [k for k in pk if k not in names]
    if missing:
        raise ValueError(f"primary_key columns not in columns: {missing}")
    out_rows: list[list[Any]] = []
    for r in rows:
        if isinstance(r, Mapping):
            vals = [r.get(n) for n in names]
        else:
            vals = list(r)
            if len(vals) != len(names):
                raise ValueError(f"row has {len(vals)} cells; expected {len(names)}")
        if encode:
            vals = [encode_cell(v, c["type"]) for v, c in zip(vals, cols, strict=True)]
        out_rows.append(vals)
    t: dict[str, Any] = {"kind": TABLE_KIND, "columns": cols, "primary_key": pk, "rows": out_rows}
    if name:
        t["name"] = name
    return t


def require_table(value: object, what: str = "table") -> dict[str, Any]:
    if not is_table(value):
        raise TypeError(f"{what} must be a flowbook table (kind={TABLE_KIND!r})")
    assert isinstance(value, dict)
    return value


def column_names(table: Mapping[str, Any]) -> list[str]:
    return [c["name"] for c in table["columns"]]


def records(table: Mapping[str, Any]) -> list[dict[str, Any]]:
    names = column_names(table)
    return [dict(zip(names, r, strict=True)) for r in table["rows"]]


def row_key(table: Mapping[str, Any], row: Sequence[Any]) -> tuple[Any, ...]:
    names = column_names(table)
    idx = [names.index(k) for k in table.get("primary_key") or []]
    return tuple(row[i] for i in idx)


def _persist(store: Any, key: str, value: Any, **kwargs: Any) -> str:
    return store.put(key, value, **kwargs)


SERIALIZER = ValueSerializer(
    name="table",
    content_type=CONTENT_TYPE_TABLE,
    matches=is_table,
    persist=_persist,
)
