"""
Routes: GET /artifacts, GET /artifacts/{key}, GET /artifacts/{key}/raw, as_excel.

Operational endpoints for browsing run results.
"""

from __future__ import annotations

import io
import json
import re
from typing import Any, cast

from fastapi import APIRouter, Query, Response

from flowbook.core.artifacts.key_utils import parse_artifact_key
from flowbook.core.artifacts.store import ArtifactNotFound
from flowbook.extensions.api.deps import get_engine
from flowbook.extensions.api.errors import to_http_error
from flowbook.extensions.api.schemas import (
    ArtifactEntry,
    ArtifactGetResponse,
    ArtifactsListResponse,
)

router = APIRouter(prefix="/artifacts", tags=["artifacts"])


def _parse_key(key: str) -> tuple[str, str, str]:
    """Return (run_id, entity_key, artifact_path). Falls back on split if parse fails."""
    try:
        return parse_artifact_key(key)
    except ValueError:
        parts = key.split("/", 1)
        run_id = parts[0] if parts else key
        rest = parts[1] if len(parts) == 2 else ""
        return (run_id, rest, "")


def _filename_safe(name: str) -> str:
    """Remove path separators and unsafe chars from filename."""
    s = name.replace("/", "_").replace("\\", "_")
    return re.sub(r'[<>:"|?*\x00-\x1f]', "_", s) or "download"


def _download_filename(key: str, store: Any, content_type: str | None = None) -> str:
    """Get filename for download: meta.filename, else fallback from key/content_type."""
    get_meta = getattr(store, "get_artifact_meta", None)
    if callable(get_meta):
        meta_result = get_meta(key)
        if isinstance(meta_result, dict):
            artifact_meta = meta_result.get("meta")
            if isinstance(artifact_meta, dict):
                fn = artifact_meta.get("filename")
                if isinstance(fn, str):
                    return _filename_safe(fn)
    # Fallback: last segment of key + extension from content_type
    parts = key.split("/")
    base = parts[-1] if parts else "artifact"
    base = _filename_safe(base)
    if content_type and ("spreadsheet" in content_type or "excel" in content_type):
        return f"{base}.xlsx" if "." not in base else base
    if base == "bytes" or base == "artifact":
        return f"{base}.bin" if "." not in base else base
    return base


@router.get("", response_model=ArtifactsListResponse)
def list_artifacts(prefix: str | None = None) -> ArtifactsListResponse:
    engine = get_engine()
    try:
        store = engine.store
        list_with_meta = getattr(store, "list_with_meta", None)
        if callable(list_with_meta):
            items = cast(list[dict[str, Any]], list_with_meta(prefix=prefix))
            keys = [i["key"] for i in items]
            entries = []
            for i in items:
                run_id, entity_key, artifact_path = _parse_key(i["key"])
                entries.append(
                    ArtifactEntry(
                        key=i["key"],
                        run_id=run_id,
                        entity_key=entity_key,
                        artifact_path=artifact_path,
                        content_type=i.get("content_type"),
                        meta=i.get("meta"),
                        created_at=i.get("created_at"),
                    )
                )
        else:
            keys = store.list(prefix=prefix)
            entries = []
            for k in keys:
                run_id, entity_key, artifact_path = _parse_key(k)
                entries.append(
                    ArtifactEntry(
                        key=k,
                        run_id=run_id,
                        entity_key=entity_key,
                        artifact_path=artifact_path,
                    )
                )
        return ArtifactsListResponse(keys=keys, entries=entries)
    except Exception as e:
        raise to_http_error(e) from e


def _raw_response(
    key: str,
    val: Any,
    store: Any = None,
    download_filename: str | None = None,
) -> Response:
    """Build Response with appropriate Content-Type and body."""
    headers: dict[str, str] = {}
    if download_filename is None and store is not None:
        download_filename = _download_filename(key, store, "application/octet-stream")
    if isinstance(val, (dict, list)):
        return Response(
            content=json.dumps(val, ensure_ascii=False),
            media_type="application/json",
        )
    if isinstance(val, bytes):
        if download_filename:
            headers["Content-Disposition"] = f'attachment; filename="{download_filename}"'
        return Response(
            content=val,
            media_type="application/octet-stream",
            headers=headers if headers else None,
        )
    # DataFrame (avoid top-level pandas import)
    if type(val).__name__ == "DataFrame":
        buf = io.BytesIO()
        val.to_parquet(buf, engine="pyarrow", index=True)
        return Response(
            content=buf.getvalue(),
            media_type="application/x-parquet",
        )
    # Fallback: JSON-serialize
    return Response(
        content=json.dumps(val, ensure_ascii=False),
        media_type="application/json",
    )


@router.get("/{key:path}/raw")
def get_artifact_raw(key: str) -> Response:
    """Return raw artifact bytes/body with Content-Type. For downloads and head."""
    engine = get_engine()
    try:
        store = engine.store
        val = store.get_any(key)
        filename = _download_filename(key, store, "application/octet-stream")
        return _raw_response(key, val, download_filename=filename)
    except Exception as e:
        raise to_http_error(e) from e


@router.get("/{key:path}/as_excel")
def get_artifact_as_excel(key: str) -> Response:
    """Return a DataFrame or table artifact as xlsx. Use for import (read/df) download.

    Tables are written with openpyxl only; DataFrames need pandas."""
    from flowbook.core.table import is_table

    engine = get_engine()
    try:
        store = engine.store
        val = store.get_any(key)
        filename = _download_filename(key, store, "application/vnd.ms-excel") or "imported.xlsx"
        if is_table(val):
            from flowbook.extensions.table.excel import write_excel_tables

            content = write_excel_tables({"out": val})
        else:
            try:
                import pandas as pd
            except ImportError:
                pd = None  # type: ignore[assignment]
            if pd is None or not isinstance(val, pd.DataFrame):
                raise ValueError(f"Artifact {key} is not a DataFrame or table; use /raw for other types")
            buf = io.BytesIO()
            val.to_excel(buf, sheet_name="out", index=False, engine="openpyxl")
            content = buf.getvalue()
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as e:
        raise to_http_error(e) from e


@router.get("/{key:path}", response_model=ArtifactGetResponse)
def get_artifact(
    key: str,
    meta_only: bool = Query(False, description="Return metadata only"),
) -> ArtifactGetResponse:
    engine = get_engine()
    try:
        store = engine.store
        get_artifact_meta = getattr(store, "get_artifact_meta", None)
        if meta_only and callable(get_artifact_meta):
            meta = get_artifact_meta(key)
            if meta is None:
                raise ArtifactNotFound(key)
            return ArtifactGetResponse(key=key, value=meta)
        val = engine.store.get(key)
        return ArtifactGetResponse(key=key, value=val)
    except Exception as e:
        raise to_http_error(e) from e
