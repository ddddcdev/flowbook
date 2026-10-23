"""Tests for sql_query / sql_query_df / sql_execute against SQLite via SqlAlchemyDatabase."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from flowbook import Databases, Engine, InMemoryArtifactsStore, Registry, register_steps
from flowbook.extensions.sqlalchemy import SqlAlchemyDatabase

pytestmark = pytest.mark.unit

SCHEMA = [
    {"sql": "CREATE TABLE client (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"},
    {
        "sql": "CREATE TABLE contract (id INTEGER PRIMARY KEY, "
        "client_id INTEGER NOT NULL REFERENCES client(id), monthly NUMERIC NOT NULL)"
    },
    {"sql": "INSERT INTO client (id, name) VALUES (:id, :name)", "params": {"id": 1, "name": "A"}},
    {
        "sql": "INSERT INTO contract (id, client_id, monthly) VALUES (1, 1, :m)",
        "params": {"m": 640000},
    },
]


def _engine(tmp_path: Path) -> tuple[Engine, SqlAlchemyDatabase]:
    db = SqlAlchemyDatabase(f"sqlite:///{tmp_path / 'biz.db'}")
    registry = Registry()
    register_steps(registry)
    engine = Engine(
        store=InMemoryArtifactsStore(), registry=registry, databases=Databases({"biz": db})
    )
    return engine, db


def _run(engine: Engine, steps: list[dict[str, Any]]) -> Any:
    with engine.create_run() as session:
        info = session.exec_plan(plan_config={"steps": steps})
        return info, session


def test_execute_then_query_with_params(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path)
    steps = [
        {"name": "init", "op": "sql_execute", "inputs": {"db": "biz", "statements": SCHEMA}},
        {
            "name": "q",
            "op": "sql_query",
            "inputs": {
                "db": "biz",
                "sql": "SELECT c.name, k.monthly FROM contract k "
                "JOIN client c ON c.id = k.client_id WHERE k.id = :id",
                "params": {"id": 1},
            },
        },
    ]
    with engine.create_run() as session:
        info = session.exec_plan(plan_config={"steps": steps})
        assert info.status == "succeeded", info.errors
        rows = session.get(info.steps[1].outputs["rows"])
    assert rows == [{"name": "A", "monthly": 640000}]
    assert info.lineage[0]["op"] == "execute"
    assert info.lineage[0]["rowcount"] == 2
    assert info.lineage[1] == {
        "step": "q",
        "db": "biz",
        "op": "query",
        "sql": steps[1]["inputs"]["sql"],
        "params": {"id": 1},
        "row_count": 1,
    }


def test_query_df(tmp_path: Path) -> None:
    engine, db = _engine(tmp_path)
    db.execute([(s["sql"], s.get("params")) for s in SCHEMA])
    steps = [
        {"name": "q", "op": "sql_query_df", "inputs": {"db": "biz", "sql": "SELECT * FROM client"}}
    ]
    with engine.create_run() as session:
        info = session.exec_plan(plan_config={"steps": steps})
        assert info.status == "succeeded", info.errors
        df = session.get_df(info.steps[0].outputs["df"])
    assert isinstance(df, pd.DataFrame)
    assert df.to_dict("records") == [{"id": 1, "name": "A"}]


def test_statements_roll_back_together(tmp_path: Path) -> None:
    engine, db = _engine(tmp_path)
    db.execute([(s["sql"], s.get("params")) for s in SCHEMA[:2]])
    bad = [
        {"sql": "INSERT INTO client (id, name) VALUES (2, 'B')"},
        # violates the foreign key: client 99 does not exist
        {"sql": "INSERT INTO contract (id, client_id, monthly) VALUES (2, 99, 1)"},
    ]
    info, _ = _run(
        engine, [{"name": "w", "op": "sql_execute", "inputs": {"db": "biz", "statements": bad}}]
    )
    assert info.status == "failed"
    assert db.query("SELECT COUNT(*) AS n FROM client") == [{"n": 0}]


def test_unknown_db_fails_run(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path)
    info, _ = _run(
        engine, [{"name": "q", "op": "sql_query", "inputs": {"db": "nope", "sql": "SELECT 1"}}]
    )
    assert info.status == "failed"
    assert "DatabaseNotConfigured" in info.errors[0]


def test_execute_requires_exactly_one_of_sql_or_statements(tmp_path: Path) -> None:
    engine, _ = _engine(tmp_path)
    info, _ = _run(engine, [{"name": "w", "op": "sql_execute", "inputs": {"db": "biz"}}])
    assert info.status == "failed"
    assert "exactly one" in info.errors[0]


def test_decimal_and_dates_are_json(tmp_path: Path) -> None:
    from decimal import Decimal

    from flowbook.extensions.steps.sql import _json_value

    assert _json_value(Decimal("5000")) == 5000
    assert _json_value(Decimal("0.25")) == "0.25"
    import datetime as dt

    assert _json_value(dt.date(2026, 11, 30)) == "2026-11-30"
    with pytest.raises(TypeError):
        _json_value(b"x")
