"""
POST /run: run a plan given inline (same model as ``flowbook run``). Works with the in-memory
store, so a UI can run plans without a config store / Postgres.

multipart/form-data fields:
- plan: plan JSON (``{"steps": [...]}`` or ``{"plan": {...}, "result_artifacts": [...]}``)
- inputs: JSON object of input values (optional)
- any file field: its bytes become the input named by the field
- entity_key: optional (default "default")
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from starlette.datastructures import UploadFile

from flowbook.core.artifacts.serializers import content_type_for_value
from flowbook.core.runtime.issues import EXIT_INPUT_ERROR, exit_code
from flowbook.extensions.api.deps import get_engine
from flowbook.extensions.api.schemas import RunResponse

router = APIRouter(tags=["run"])


def _plan_from_text(text: str) -> dict[str, Any]:
    try:
        cfg = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"plan is not valid JSON: {e}") from e
    if not isinstance(cfg, dict):
        raise ValueError("plan must be a JSON object")
    if isinstance(cfg.get("plan"), dict):
        inner = dict(cfg["plan"])
        if "result_artifacts" in cfg and "result_artifacts" not in inner:
            inner["result_artifacts"] = cfg["result_artifacts"]
        cfg = inner
    if not isinstance(cfg.get("steps"), list) or not cfg["steps"]:
        raise ValueError("plan has no steps")
    return cfg


@router.post("/run", response_model=RunResponse)
async def run_plan(request: Request) -> RunResponse:
    from flowbook.run_cli import InputError, preflight

    form = await request.form()
    engine = get_engine()
    try:
        plan_text = form.get("plan")
        if not isinstance(plan_text, str):
            raise ValueError("form field 'plan' (JSON text) is required")
        plan_cfg = _plan_from_text(plan_text)
        inputs_text = form.get("inputs")
        inputs: dict[str, Any] = {}
        if isinstance(inputs_text, str) and inputs_text.strip():
            parsed = json.loads(inputs_text)
            if not isinstance(parsed, dict):
                raise ValueError("inputs must be a JSON object")
            inputs.update(parsed)
        for name, value in form.multi_items():
            if isinstance(value, UploadFile):
                inputs[name] = await value.read()
        preflight(plan_cfg, inputs, engine.registry)
    except (ValueError, InputError, json.JSONDecodeError) as e:
        raise HTTPException(status_code=422, detail={"exit_code": EXIT_INPUT_ERROR, "error": str(e)}) from e

    entity_key = form.get("entity_key")
    entity_key = entity_key if isinstance(entity_key, str) and entity_key else "default"
    with engine.create_run(entity_key=entity_key) as session:
        for k, v in inputs.items():
            session.put_input_value(k, v)
        info = session.exec_plan(plan_config=plan_cfg)
        steps = []
        for s in info.steps:
            types: dict[str, str] = {}
            for out_name, key in (s.outputs or {}).items():
                try:
                    types[out_name] = content_type_for_value(session.store.get_any(key))
                except Exception:
                    types[out_name] = "unknown"
            steps.append(
                {
                    "name": s.name,
                    "status": s.status,
                    "outputs": dict(s.outputs or {}),
                    "content_types": types,
                    "error": s.error,
                }
            )
    return RunResponse(
        run_id=info.run_id,
        status=info.status,
        artifacts_written=list(info.artifacts_written),
        errors=list(info.errors),
        steps=steps,
        warnings=list(info.warnings),
        issues=list(info.issues),
        exit_code=exit_code(info.status, info.warnings, info.issues),
    )
