"""Table steps without third-party dependencies: validate, diff."""

from __future__ import annotations

from typing import Any

from flowbook.core.registry.base_op import BaseInputs, BaseOp, BaseOutputs
from flowbook.core.registry.step_decorator import register_from_steps, step
from flowbook.core.runtime.store import RunStore
from flowbook.extensions.table.ops import (
    diff_table,
    diff_tables,
    issues_report,
    issues_table,
    validate_table,
)


@step("table_validate")
class TableValidateOp(BaseOp):
    """Validate a table (types, nullability, primary key, plus rules).

    Issues go to the run result (errors / warnings / review) and set the CLI exit code.
    Outputs: report (dict with counts and issues), issues (table, for Excel output).
    """

    class Inputs(BaseInputs):
        table: dict[str, Any]
        rules: list[dict[str, Any]] = []

    class Outputs(BaseOutputs):
        report: dict[str, Any]
        issues: dict[str, Any]

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        found = validate_table(inp.table, inp.rules)
        out = self.Outputs(report=issues_report(found), issues=issues_table(found)).model_dump(mode="python")
        out["_issues"] = found
        return out


@step("table_diff")
class TableDiffOp(BaseOp):
    """Match two tables by key and report added / removed / changed rows.

    key defaults to the tables' primary_key. Outputs: diff (dict), table (flattened, for Excel).
    """

    class Inputs(BaseInputs):
        before: dict[str, Any]
        after: dict[str, Any]
        key: list[str] | None = None
        compare_columns: list[str] | None = None
        changes_severity: str | None = None

    class Outputs(BaseOutputs):
        diff: dict[str, Any]
        table: dict[str, Any]

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        d = diff_tables(inp.before, inp.after, key=inp.key, compare_columns=inp.compare_columns)
        out = self.Outputs(diff=d, table=diff_table(d)).model_dump(mode="python")
        c = d["counts"]
        if inp.changes_severity and (c["added"] or c["removed"] or c["changed"]):
            out["_issues"] = [
                {
                    "severity": inp.changes_severity,
                    "rule": "diff",
                    "message": f"differences: added={c['added']} removed={c['removed']} changed={c['changed']}",
                }
            ]
        return out


register = register_from_steps()
