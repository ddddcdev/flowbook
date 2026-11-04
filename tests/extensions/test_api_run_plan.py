"""POST /run: inline plan + file inputs (in-memory store)."""

from __future__ import annotations

import io
import json

import openpyxl
import pytest
from fastapi.testclient import TestClient

from flowbook.extensions.api.app import app
from flowbook.extensions.api.deps import get_engine

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _memory(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("FLOWBOOK_DATABASE_URL", raising=False)
    get_engine.cache_clear()
    yield
    get_engine.cache_clear()


def _xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["id", "qty"])
    ws.append(["a", 1])
    ws.append(["a", 2])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


PLAN = {
    "steps": [
        {"name": "read", "op": "table_read_excel", "inputs": {"data": "@src", "primary_key": ["id"]}},
        {"name": "check", "op": "table_validate", "inputs": {"table": "@read/table"}},
    ]
}


def test_run_inline_plan() -> None:
    client = TestClient(app)
    r = client.post("/run", data={"plan": json.dumps(PLAN)}, files={"src": ("b.xlsx", _xlsx())})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "succeeded"
    assert body["exit_code"] == 2
    assert [i["rule"] for i in body["issues"]] == ["primary_key"]
    assert body["steps"][0]["content_types"]["table"] == "application/vnd.flowbook.table+json"
    key = body["steps"][0]["outputs"]["table"]
    t = client.get(f"/artifacts/{key}").json()["value"]
    assert t["kind"] == "flowbook.table"
    x = client.get(f"/artifacts/{key}/as_excel")
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_run_missing_input() -> None:
    client = TestClient(app)
    r = client.post("/run", data={"plan": json.dumps(PLAN)})
    assert r.status_code == 422
    assert r.json()["detail"]["exit_code"] == 3
