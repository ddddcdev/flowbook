"""Table flow end to end. Runs with or without pandas (CI runs it in a pandas-free env)."""

from __future__ import annotations

import datetime as dt
import io
import json
from pathlib import Path

import pytest

openpyxl = pytest.importorskip("openpyxl")

from flowbook import Engine, InMemoryArtifactsStore, Registry, discover_steps  # noqa: E402
from flowbook.core.runtime.issues import EXIT_INPUT_ERROR, EXIT_OK, EXIT_VALIDATION_ERROR  # noqa: E402
from flowbook.core.table import is_table  # noqa: E402
from flowbook.run_cli import run_plan_file  # noqa: E402

pytestmark = pytest.mark.unit


def _book(rows: list[list[object]], sample_row: bool = True) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["title row"])  # junk above the header
    ws.append(["code", "name", "amount", "since"])
    if sample_row:
        ws.append(["(例) A-000", "サンプル", 0, dt.datetime(2000, 1, 1)])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


BEFORE = [["A-001", "りんご", 120, dt.datetime(2026, 1, 5)], ["A-002", "みかん", 80, dt.datetime(2026, 2, 1)]]
AFTER = [["A-001", "りんご", 150, dt.datetime(2026, 1, 5)], ["A-003", "ぶどう", 300, dt.datetime(2026, 3, 1)]]

READ = {
    "sheet": 0,
    "header_row": 2,
    "skip_rows_after_header": 1,
    "primary_key": ["code"],
    "columns": [
        {"name": "code", "type": "string", "nullable": False},
        "name",
        {"name": "amount", "type": "decimal"},
        {"name": "since", "type": "date"},
    ],
}

PLAN = {
    "name": "table_flow",
    "steps": [
        {"name": "before", "op": "table_read_excel", "inputs": {"data": "@before", **READ}},
        {"name": "after", "op": "table_read_excel", "inputs": {"data": "@after", **READ}},
        {
            "name": "check",
            "op": "table_validate",
            "inputs": {
                "table": "@after/table",
                "rules": [{"type": "range", "column": "amount", "max": 200, "severity": "review"}],
            },
        },
        {"name": "diff", "op": "table_diff", "inputs": {"before": "@before/table", "after": "@after/table"}},
        {
            "name": "export",
            "op": "table_write_excel",
            "inputs": {"sheets": {"after": "@after/table", "diff": "@diff/table", "issues": "@check/issues"}},
        },
    ],
    "result_artifacts": [{"step": "export", "key": "data"}],
}


def _engine() -> Engine:
    reg = Registry()
    discover_steps(reg)
    return Engine(store=InMemoryArtifactsStore(), registry=reg)


def test_table_flow_session() -> None:
    with _engine().create_run() as s:
        s.put_input_value("before", _book(BEFORE))
        s.put_input_value("after", _book(AFTER))
        info = s.exec_plan(plan_config=PLAN)
        assert info.status == "succeeded", info.errors
        after = s.get_dict(info.steps[1].outputs["table"])
        assert is_table(after)
        assert after["rows"][0] == ["A-001", "りんご", "150", "2026-01-05"]
        diff = s.get_dict(info.steps[3].outputs["diff"])
        assert diff["counts"] == {"added": 1, "removed": 1, "changed": 1, "unchanged": 0}
        assert [i["severity"] for i in info.issues] == ["review"]
        out = s.store.get_bytes(info.steps[4].outputs["data"])
    wb = openpyxl.load_workbook(io.BytesIO(out))
    assert wb.sheetnames == ["after", "diff", "issues"]


def test_validate_errors() -> None:
    bad = [["A-001", "x", "abc", None], ["A-001", "y", 1, None], [None, "z", 2, None]]
    plan = {
        "steps": [PLAN["steps"][0], {"name": "check", "op": "table_validate", "inputs": {"table": "@before/table"}}]
    }
    plan["steps"][0] = {
        **plan["steps"][0],
        "inputs": {**plan["steps"][0]["inputs"], "columns": ["code", "name", "amount", "since"]},
    }
    with _engine().create_run() as s:
        s.put_input_value("before", _book(bad))
        info = s.exec_plan(plan_config=plan)
    assert info.status == "succeeded", info.errors
    rules = sorted({i["rule"] for i in info.issues})
    assert rules == ["primary_key"]  # duplicate + empty key
    # header on sheet row 2, sample row 3 skipped -> data rows start at sheet row 4
    assert sorted(i["sheet_row"] for i in info.issues) == [5, 6]


def test_cli_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(
        json.dumps(
            {
                "plan": {k: v for k, v in PLAN.items() if k != "result_artifacts"},
                "result_artifacts": PLAN["result_artifacts"],
            }
        )
    )
    (tmp_path / "b.xlsx").write_bytes(_book(BEFORE))
    (tmp_path / "a.xlsx").write_bytes(
        _book([r for r in AFTER if r[2] != 300] + [["A-004", "もも", 90, dt.datetime(2026, 4, 1)]])
    )
    code = run_plan_file(
        plan_file,
        [f"before=@{tmp_path / 'b.xlsx'}", f"after=@{tmp_path / 'a.xlsx'}"],
        as_json=True,
        out=tmp_path / "out",
    )
    res = json.loads(capsys.readouterr().out)
    assert res["status"] == "succeeded", res
    assert code == EXIT_OK
    assert res["files"] == [str(tmp_path / "out" / "export.data.xlsx")]


def test_cli_validation_error_exit(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(
        json.dumps(
            {
                "steps": PLAN["steps"][:1]
                + [
                    {
                        "name": "check",
                        "op": "table_validate",
                        "inputs": {"table": "@before/table", "rules": [{"type": "row_count", "min": 5}]},
                    }
                ]
            }
        )
    )
    (tmp_path / "b.xlsx").write_bytes(_book(BEFORE))
    code = run_plan_file(plan_file, [f"before=@{tmp_path / 'b.xlsx'}"])
    assert code == EXIT_VALIDATION_ERROR
    assert "row count 2 < 5" in capsys.readouterr().out


def test_cli_input_error(tmp_path: Path) -> None:
    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps({"steps": PLAN["steps"][:1]}))
    assert run_plan_file(plan_file, []) == EXIT_INPUT_ERROR  # missing @before
    assert run_plan_file(tmp_path / "nope.json", []) == EXIT_INPUT_ERROR
