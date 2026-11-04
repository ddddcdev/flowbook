"""
pandas DataFrame support (extra ``[pandas]``; included in ``[excel]``, ``[postgres]``, ``[full]``).

Registers:
- the ``dataframe`` value serializer (entry point group ``flowbook.serializers``), so step
  outputs that are DataFrames are stored as before (content type ``application/vnd.dataframe``);
- ``put_df`` / ``get_df`` / ``put_input_df`` on core stores and RunSession (entry point group
  ``flowbook.methods``). Stores with a native ``put_df`` (e.g. PostgresArtifactsStore) keep it.

Importing this module requires pandas.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from flowbook.core.artifacts.serializers import ValueSerializer

CONTENT_TYPE_DATAFRAME = "application/vnd.dataframe"


def _require_df(df: object, what: str = "put_df") -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        raise TypeError(f"{what} expects pandas.DataFrame; got {type(df).__name__}")
    return df


def _inner(obj: object) -> Any | None:
    """Delegate target: DefaultRunStore.artifacts / RunSession.store; None for leaf stores."""
    d = getattr(obj, "__dict__", {})
    for attr in ("artifacts", "store"):
        if attr in d:
            return d[attr]
    return None


def put_df(self: Any, key: str, df: Any, **kwargs: Any) -> str:
    _require_df(df)
    inner = _inner(self)
    if inner is not None:
        return inner.put_df(key, df, **kwargs)
    return self.put_object(key, df, **kwargs)


def get_df(self: Any, key: str) -> pd.DataFrame:
    inner = _inner(self)
    v = inner.get_df(key) if inner is not None else self.get_any(key)
    if not isinstance(v, pd.DataFrame):
        raise TypeError(f"artifact is not DataFrame: {key}")
    return v


def put_input_df(self: Any, name: str, df: Any) -> str:
    """RunSession.put_input_df (kept for compatibility; same as put_input_value)."""
    _require_df(df, "put_input_df")
    return self.put_input_value(name, df)


def _is_df(value: object) -> bool:
    return isinstance(value, pd.DataFrame)


def _persist(store: Any, key: str, value: Any, **kwargs: Any) -> str:
    return store.put_df(key, value, **kwargs)


SERIALIZER = ValueSerializer(
    name="dataframe",
    content_type=CONTENT_TYPE_DATAFRAME,
    matches=_is_df,
    persist=_persist,
)
