"""Tests for Databases injection and run-level _lineage aggregation."""

from __future__ import annotations

from typing import Any

import pytest

from flowbook import (
    DatabaseNotConfigured,
    Databases,
    DefaultRunStore,
    Engine,
    InMemoryArtifactsStore,
    InMemoryConfigStore,
    Registry,
)
from flowbook.core.registry.base_op import BaseInputs, BaseOp, BaseOutputs
from flowbook.core.runtime.build import build
from flowbook.core.runtime.context import RunContext
from flowbook.core.runtime.executor import execute_plan

pytestmark = pytest.mark.unit


class _FakeDb:
    def query(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        return [{"sql": sql}]

    def execute(self, statements: Any) -> int:
        return len(statements)


class _UsesDbOp(BaseOp):
    class Inputs(BaseInputs):
        db: str

    class Outputs(BaseOutputs):
        n: int

    def __call__(self, inputs: dict[str, Any], store: Any) -> dict[str, Any]:
        rows = store.databases.get(inputs["db"]).query("SELECT 1")
        return {"n": len(rows), "_lineage": [{"db": inputs["db"], "op": "query"}]}


def test_databases_get_unknown_lists_configured() -> None:
    dbs = Databases({"biz": _FakeDb()})
    assert dbs.names() == ["biz"]
    with pytest.raises(DatabaseNotConfigured, match=r"'other'.*\['biz'\]"):
        dbs.get("other")


def test_default_run_store_has_empty_databases() -> None:
    store = DefaultRunStore(artifacts=InMemoryArtifactsStore(), configs=InMemoryConfigStore())
    assert store.databases.names() == []


def test_engine_injects_databases_into_run_store() -> None:
    registry = Registry()
    registry.register("uses_db", _UsesDbOp())
    engine = Engine(
        store=InMemoryArtifactsStore(),
        registry=registry,
        databases=Databases({"biz": _FakeDb()}),
    )
    with engine.create_run() as session:
        info = session.exec_plan(
            plan_config={"steps": [{"name": "s", "op": "uses_db", "inputs": {"db": "biz"}}]}
        )
    assert info.status == "succeeded"
    assert info.lineage == [{"step": "s", "db": "biz", "op": "query"}]
    assert not any("_lineage" in k for k in info.artifacts_written)


def test_lineage_is_merged_into_results_meta() -> None:
    captured: dict[str, Any] = {}

    class _Store(DefaultRunStore):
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
            captured[status] = meta

    store = _Store(
        artifacts=InMemoryArtifactsStore(),
        configs=InMemoryConfigStore(),
        databases=Databases({"biz": _FakeDb()}),
    )
    registry = Registry()
    registry.register("uses_db", _UsesDbOp())
    plan = build({"steps": [{"name": "s", "op": "uses_db", "inputs": {"db": "biz"}}]})
    ctx = RunContext(run_id="r1", entity_key="default", store=store, registry=registry, bindings={})

    info = execute_plan(plan, ctx)

    assert info.status == "succeeded"
    assert captured["succeeded"]["lineage"] == [{"step": "s", "db": "biz", "op": "query"}]
    assert "lineage" not in (captured["running"] or {})
