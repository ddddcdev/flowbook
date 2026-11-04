"""
Excel <-> flowbook table with openpyxl only (no pandas).
"""

from __future__ import annotations

import datetime as _dt
import io
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from flowbook.core.table import (
    column,
    encode_cell,
    infer_column_type,
    make_table,
    require_table,
)

_EXCEL_SHEET_NAME_MAX = 31


def _open(data: bytes | None, path: str | None) -> Any:
    if data is None and not path:
        raise ValueError("either data (bytes) or path is required")
    src: Any = io.BytesIO(data) if data is not None else path
    return load_workbook(src, read_only=True, data_only=True)


def _pick_sheet(wb: Any, sheet: int | str) -> Any:
    if isinstance(sheet, int):
        names = wb.sheetnames
        if sheet < 0 or sheet >= len(names):
            raise ValueError(f"sheet index {sheet} out of range (sheets: {names})")
        return wb[names[sheet]]
    if sheet not in wb.sheetnames:
        raise ValueError(f"sheet not found: {sheet!r} (sheets: {wb.sheetnames})")
    return wb[sheet]


def _header_name(v: object, i: int) -> str:
    if v is None or (isinstance(v, str) and not v.strip()):
        return f"column_{i + 1}"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_excel_table(
    data: bytes | None = None,
    *,
    path: str | None = None,
    sheet: int | str = 0,
    header_row: int = 1,
    skip_rows_after_header: int = 0,
    exclude_rows: Sequence[int] = (),
    columns: Sequence[str | Mapping[str, Any]] | None = None,
    all_string: bool = False,
    primary_key: Sequence[str] = (),
    stop_at_blank_row: bool = True,
    name: str | None = None,
) -> dict[str, Any]:
    """Read one sheet as a table.

    header_row: 1-based row number of the header.
    skip_rows_after_header: rows right below the header to drop (e.g. sample / example rows).
    exclude_rows: extra 1-based sheet row numbers to drop.
    columns: optional selection / typing. Each item is a header name, or
        {"name", "type", "nullable", "source"} where source is the header label in the sheet
        (defaults to name). Without columns, all header columns are read and typed by inference
        (or as string when all_string).
    all_string: read every column as string (Excel number 123.0 -> "123", dates -> ISO).
    """
    wb = _open(data, path)
    try:
        ws = _pick_sheet(wb, sheet)
        rows_iter = ws.iter_rows(min_row=header_row, values_only=True)
        try:
            header = list(next(rows_iter))
        except StopIteration as e:
            raise ValueError(f"header row {header_row} is beyond the sheet") from e
        while header and (header[-1] is None or (isinstance(header[-1], str) and not header[-1].strip())):
            header.pop()
        if not header:
            raise ValueError(f"header row {header_row} is empty")
        labels = [_header_name(v, i) for i, v in enumerate(header)]

        excluded = set(exclude_rows)
        raw_rows: list[list[Any]] = []
        source_rows: list[int] = []
        row_no = header_row
        for r in rows_iter:
            row_no += 1
            if row_no <= header_row + skip_rows_after_header or row_no in excluded:
                continue
            cells = list(r[: len(labels)]) + [None] * max(0, len(labels) - len(r))
            if all(c is None or (isinstance(c, str) and not c.strip()) for c in cells):
                if stop_at_blank_row:
                    break
                continue
            raw_rows.append(cells)
            source_rows.append(row_no)
    finally:
        wb.close()

    if columns:
        specs: list[dict[str, Any]] = []
        for c in columns:
            if isinstance(c, str):
                specs.append({"name": c, "source": c})
            else:
                specs.append({**c, "source": c.get("source", c["name"])})
        missing = [s["source"] for s in specs if s["source"] not in labels]
        if missing:
            raise ValueError(f"columns not found in header: {missing} (header: {labels})")
        idx = [labels.index(s["source"]) for s in specs]
        cols = []
        for s, i in zip(specs, idx, strict=True):
            t = "string" if all_string else s.get("type") or infer_column_type(r[i] for r in raw_rows)
            cols.append(column(s["name"], t, bool(s.get("nullable", True))))
        picked = [[r[i] for i in idx] for r in raw_rows]
    else:
        dup = sorted({n for n in labels if labels.count(n) > 1})
        if dup:
            raise ValueError(f"duplicate header labels: {dup}; pass columns to select / rename")
        cols = [
            column(n, "string" if all_string else infer_column_type(r[i] for r in raw_rows))
            for i, n in enumerate(labels)
        ]
        picked = raw_rows

    rows_out = []
    for r_i, r in enumerate(picked):
        out = []
        for v, c in zip(r, cols, strict=True):
            try:
                out.append(encode_cell(v, c["type"]))
            except (ValueError, InvalidOperation) as e:
                raise ValueError(
                    f"sheet row {source_rows[r_i]}, column {c['name']!r}: cannot read {v!r} as {c['type']}"
                ) from e
        rows_out.append(out)
    t = make_table(cols, rows_out, primary_key=list(primary_key), name=name, encode=False)
    t["source_rows"] = source_rows  # 1-based sheet row of each data row (for issue reports)
    return t


def _excel_value(v: Any, t: str) -> Any:
    if v is None:
        return None
    try:
        if t == "date" and isinstance(v, str):
            return _dt.date.fromisoformat(v[:10])
        if t == "datetime" and isinstance(v, str):
            return _dt.datetime.fromisoformat(v)
        if t == "decimal" and isinstance(v, str):
            return Decimal(v)
    except ValueError:
        return v
    return v


def write_excel_tables(sheets: Mapping[str, Any]) -> bytes:
    """Write tables to one workbook: {sheet_name: table}. One sheet = one table."""
    if not sheets:
        raise ValueError("at least one sheet is required")
    wb = Workbook()
    default = wb.active
    for sheet_name, t in sheets.items():
        table = require_table(t, f"sheet {sheet_name!r}")
        title = str(sheet_name)[:_EXCEL_SHEET_NAME_MAX]
        ws = wb.create_sheet(title=title)
        cols = table["columns"]
        ws.append([c["name"] for c in cols])
        for r in table["rows"]:
            ws.append([_excel_value(v, c["type"]) for v, c in zip(r, cols, strict=True)])
        for i, c in enumerate(cols, start=1):
            if c["type"] in ("date", "datetime"):
                fmt = "yyyy-mm-dd" if c["type"] == "date" else "yyyy-mm-dd hh:mm:ss"
                for (cell,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    cell.number_format = fmt
            width = max([len(str(c["name"]))] + [len(str(r[i - 1])) for r in table["rows"][:200]] + [4])
            ws.column_dimensions[get_column_letter(i)].width = min(width + 2, 60)
        ws.freeze_panes = "A2"
    if default is not None:
        wb.remove(default)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
