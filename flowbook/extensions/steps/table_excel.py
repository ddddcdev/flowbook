"""Table <-> Excel steps (openpyxl only; extra [table])."""

from __future__ import annotations

from typing import Any

from flowbook.core.registry.base_op import BaseInputs, BaseOp, BaseOutputs
from flowbook.core.registry.step_decorator import register_from_steps, step
from flowbook.core.runtime.store import RunStore
from flowbook.extensions.table.excel import read_excel_table, write_excel_tables


@step("table_read_excel")
class TableReadExcelOp(BaseOp):
    """Read one Excel sheet into a table (no pandas).

    data: workbook bytes (or path). header_row is 1-based. skip_rows_after_header drops sample
    rows under the header; exclude_rows drops given sheet rows. columns selects / renames / types
    columns ({"name", "type", "nullable", "source"}); all_string reads every column as string.
    """

    class Inputs(BaseInputs):
        data: bytes | None = None
        path: str | None = None
        sheet: int | str = 0
        header_row: int = 1
        skip_rows_after_header: int = 0
        exclude_rows: list[int] = []
        columns: list[str | dict[str, Any]] | None = None
        all_string: bool = False
        primary_key: list[str] = []
        stop_at_blank_row: bool = True
        name: str | None = None

    class Outputs(BaseOutputs):
        table: dict[str, Any]

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        t = read_excel_table(
            inp.data,
            path=inp.path,
            sheet=inp.sheet,
            header_row=inp.header_row,
            skip_rows_after_header=inp.skip_rows_after_header,
            exclude_rows=inp.exclude_rows,
            columns=inp.columns,
            all_string=inp.all_string,
            primary_key=inp.primary_key,
            stop_at_blank_row=inp.stop_at_blank_row,
            name=inp.name,
        )
        return self.Outputs(table=t).model_dump(mode="python")


@step("table_write_excel")
class TableWriteExcelOp(BaseOp):
    """Write tables to one workbook: sheets = {sheet_name: table}. One sheet = one table."""

    class Inputs(BaseInputs):
        sheets: dict[str, dict[str, Any]]

    class Outputs(BaseOutputs):
        data: bytes

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        return {"data": write_excel_tables(inp.sheets)}


register = register_from_steps()
