"""Table <-> pandas DataFrame conversion steps (extra [pandas])."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd
from pydantic import ConfigDict

from flowbook.core.registry.base_op import BaseInputs, BaseOp, BaseOutputs
from flowbook.core.registry.step_decorator import register_from_steps, step
from flowbook.core.runtime.store import RunStore
from flowbook.core.table import column_names, infer_column_type, make_table, require_table
from flowbook.extensions.steps._types import DataFrame


def table_to_df(table: dict[str, Any]) -> pd.DataFrame:
    t = require_table(table)
    return pd.DataFrame(t["rows"], columns=column_names(t))


def _py(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if v is pd.NaT:
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    item = getattr(v, "item", None)  # numpy scalar -> Python
    if callable(item) and not isinstance(v, (int, float, str, bool)):
        return item()
    return v


def df_to_table(df: pd.DataFrame, primary_key: list[str] | None = None, name: str | None = None) -> dict[str, Any]:
    names = [str(c) for c in df.columns]
    rows = [[_py(v) for v in r] for r in df.itertuples(index=False, name=None)]
    cols = [{"name": n, "type": infer_column_type(r[i] for r in rows)} for i, n in enumerate(names)]
    return make_table(cols, rows, primary_key=primary_key, name=name)


@step("table_to_df")
class TableToDfOp(BaseOp):
    """Convert a table to a pandas DataFrame."""

    class Inputs(BaseInputs):
        table: dict[str, Any]

    class Outputs(BaseOutputs):
        model_config = ConfigDict(arbitrary_types_allowed=True)
        df: DataFrame

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        return self.Outputs(df=table_to_df(inp.table)).model_dump(mode="python")


@step("df_to_table")
class DfToTableOp(BaseOp):
    """Convert a pandas DataFrame to a table (types inferred)."""

    class Inputs(BaseInputs):
        model_config = ConfigDict(arbitrary_types_allowed=True)
        df: DataFrame
        primary_key: list[str] = []
        name: str | None = None

    class Outputs(BaseOutputs):
        table: dict[str, Any]

    def __call__(self, inputs: dict[str, Any], store: RunStore) -> dict[str, Any]:
        inp = self.Inputs.model_validate(inputs)
        return {"table": df_to_table(inp.df, inp.primary_key, inp.name)}


register = register_from_steps()
