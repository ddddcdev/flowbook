"""
``flowbook run``: execute a plan file locally (in-memory store). No optional dependency needed.

    flowbook run --plan plan.json --input src=@book.xlsx --input sheet=Sheet1 [--json] [--out DIR]

Input values:
- ``key=@path``     file contents as bytes
- ``key=str:text``  string as-is
- ``key=json:...``  JSON value
- ``key=value``     JSON if it parses (numbers, true/false, null, [..], {..}); otherwise string

``--database name=URL`` registers a SQLAlchemy database for SQL steps (extra [sql]).

Exit codes: see flowbook.core.runtime.issues (0 ok, 1 warnings, 2 validation error / failed,
3 invalid input).
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from flowbook.core.runtime.issues import (
    EXIT_INPUT_ERROR,
    count_issues,
    exit_code,
)


class InputError(ValueError):
    """Invalid CLI input (exit code 3)."""


def parse_input(item: str) -> tuple[str, Any]:
    if "=" not in item:
        raise InputError(f"--input must be key=value: {item!r}")
    key, raw = item.split("=", 1)
    key = key.strip()
    if not key:
        raise InputError(f"--input has empty key: {item!r}")
    if raw.startswith("@"):
        p = Path(raw[1:]).expanduser()
        if not p.is_file():
            raise InputError(f"--input {key}: file not found: {p}")
        return key, p.read_bytes()
    if raw.startswith("str:"):
        return key, raw[4:]
    if raw.startswith("json:"):
        try:
            return key, json.loads(raw[5:])
        except json.JSONDecodeError as e:
            raise InputError(f"--input {key}: invalid JSON: {e}") from e
    try:
        return key, json.loads(raw)
    except json.JSONDecodeError:
        return key, raw


def load_plan_file(path: str | Path) -> dict[str, Any]:
    p = Path(path).expanduser()
    if not p.is_file():
        raise InputError(f"plan file not found: {p}")
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise InputError(f"cannot read plan {p}: {e}") from e
    if not isinstance(cfg, dict):
        raise InputError("plan file must be a JSON object")
    if isinstance(cfg.get("plan"), dict):
        inner = dict(cfg["plan"])
        if "result_artifacts" in cfg and "result_artifacts" not in inner:
            inner["result_artifacts"] = cfg["result_artifacts"]
        cfg = inner
    if not isinstance(cfg.get("steps"), list) or not cfg["steps"]:
        raise InputError("plan has no steps")
    return cfg


def _preflight(plan_cfg: dict[str, Any], inputs: dict[str, Any], registry: Any) -> None:
    from flowbook.core.registry.registry import UnknownOp
    from flowbook.core.runtime.build import build
    from flowbook.core.runtime.resolve import collect_refs_in_inputs

    try:
        plan = build(plan_cfg)
    except (KeyError, ValueError, TypeError) as e:
        raise InputError(f"invalid plan: {e}") from e
    available = set(inputs)
    problems: list[str] = []
    for s in plan.steps:
        try:
            op = registry.get(s.op)
        except UnknownOp:
            from flowbook.core.registry.extensions import SKIPPED_STEP_MODULES

            hint = ""
            if SKIPPED_STEP_MODULES:
                deps = sorted(set(SKIPPED_STEP_MODULES.values()))
                hint = f" (some steps are unavailable; missing: {', '.join(deps)})"
            problems.append(f"step {s.name!r}: unknown op {s.op!r}{hint}")
            continue
        missing = sorted(
            r
            for r in collect_refs_in_inputs(s.inputs)
            if r not in available and f"{r.split('/')[0]}/*" not in available
        )
        if missing:
            problems.append(f"step {s.name!r}: missing inputs {missing}")
        allowed = op.Inputs.allowed_keys()
        if allowed:
            req = set(op.Inputs.required_keys())
            given = set(s.inputs)
            if req - given:
                problems.append(f"step {s.name!r}: required inputs not set {sorted(req - given)}")
            if given - allowed:
                problems.append(f"step {s.name!r}: unknown inputs {sorted(given - allowed)}")
        for out in op.Outputs.allowed_keys():
            available.add(f"{s.name}/{out}")
        if not op.Outputs.allowed_keys():
            available.add(f"{s.name}/*")
    if problems:
        raise InputError("; ".join(problems))


def _databases(specs: Sequence[str]) -> Any:
    from flowbook.core.databases.store import Databases

    dbs: dict[str, Any] = {}
    for spec in specs:
        if "=" not in spec:
            raise InputError(f"--database must be name=URL: {spec!r}")
        name, url = spec.split("=", 1)
        try:
            from flowbook.extensions.sqlalchemy.database import SqlAlchemyDatabase
        except ImportError as e:
            raise InputError('--database needs sqlalchemy: pip install "flowbook[sql]"') from e
        dbs[name.strip()] = SqlAlchemyDatabase(url)
    return Databases(dbs=dbs)


def _suffix(value: Any) -> str:
    if isinstance(value, (bytes, bytearray)):
        if bytes(value[:4]) == b"PK\x03\x04":
            return ".xlsx"
        return ".bin"
    return ".json"


def _write_outputs(session: Any, info: Any, out_dir: Path, paths: list[str] | None) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for s in info.steps:
        for out_name, key in (s.outputs or {}).items():
            logical = f"{s.name}/{out_name}"
            if paths is not None and logical not in paths:
                continue
            value = session.store.get_any(key)
            target = out_dir / f"{s.name}.{out_name}{_suffix(value)}"
            if isinstance(value, (bytes, bytearray)):
                target.write_bytes(bytes(value))
            else:
                try:
                    text = json.dumps(value, ensure_ascii=False, indent=2, default=str)
                except TypeError:
                    text = json.dumps(str(value), ensure_ascii=False)
                target.write_text(text + "\n", encoding="utf-8")
            written.append(str(target))
    return written


def run_plan_file(
    plan: str | Path,
    inputs: Sequence[str] = (),
    *,
    as_json: bool = False,
    out: str | Path | None = None,
    out_all: bool = False,
    databases: Sequence[str] = (),
) -> int:
    from flowbook.core.artifacts.memory_store import InMemoryArtifactsStore
    from flowbook.core.engine.engine import Engine
    from flowbook.core.registry.extensions import discover_steps
    from flowbook.core.registry.registry import Registry

    def fail_input(msg: str) -> int:
        if as_json:
            print(json.dumps({"status": "invalid_input", "exit_code": EXIT_INPUT_ERROR, "errors": [msg]}))
        else:
            print(f"error: {msg}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    try:
        plan_cfg = load_plan_file(plan)
        parsed = dict(parse_input(i) for i in inputs)
        registry = Registry()
        discover_steps(registry)
        _preflight(plan_cfg, parsed, registry)
        dbs = _databases(databases)
    except InputError as e:
        return fail_input(str(e))

    engine = Engine(store=InMemoryArtifactsStore(), registry=registry, databases=dbs)
    with engine.create_run() as session:
        for k, v in parsed.items():
            session.put_input_value(k, v)
        info = session.exec_plan(plan_config=plan_cfg)

        code = exit_code(info.status, info.warnings, info.issues)
        written: list[str] = []
        if out is not None:
            if out_all:
                paths = None
            elif plan_cfg.get("result_artifacts"):
                paths = [f"{r['step']}/{r['key']}" for r in plan_cfg["result_artifacts"]]
            else:
                paths = [f"{info.steps[-1].name}/{k}" for k in (info.steps[-1].outputs or {})] if info.steps else []
            written = _write_outputs(session, info, Path(out), paths)

    counts = count_issues(info.issues)
    if as_json:
        print(
            json.dumps(
                {
                    "run_id": info.run_id,
                    "status": info.status,
                    "exit_code": code,
                    "issue_counts": counts,
                    "issues": info.issues,
                    "warnings": info.warnings,
                    "errors": info.errors,
                    "steps": [
                        {"name": s.name, "status": s.status, "outputs": dict(s.outputs or {}), "error": s.error}
                        for s in info.steps
                    ],
                    "files": written,
                },
                ensure_ascii=False,
                default=str,
            )
        )
        return code

    print(f"run {info.run_id}: {info.status}")
    for s in info.steps:
        line = f"  {s.status:9} {s.name}"
        if s.error:
            line += f"  {s.error}"
        print(line)
    if any(counts.values()):
        print(f"issues: error={counts['error']} warning={counts['warning']} review={counts['review']}")
        for i in info.issues[:50]:
            where = ""
            if i.get("sheet_row") is not None:
                where = f" sheet row {i['sheet_row']}"
            elif i.get("row") is not None:
                where = f" row {i['row']}"
            print(f"  [{i['severity']}] {i.get('step', '')}{where}: {i['message']}")
        if len(info.issues) > 50:
            print(f"  ... {len(info.issues) - 50} more (use --json)")
    for w in info.warnings:
        print(f"warning: {w}")
    for e in info.errors:
        print(f"error: {e}", file=sys.stderr)
    for f in written:
        print(f"wrote {f}")
    return code


def add_argparse(subparsers: Any) -> None:
    p = subparsers.add_parser("run", help="run a plan file (in-memory store)")
    p.add_argument("--plan", required=True, help="plan JSON file")
    p.add_argument("--input", action="append", default=[], help="key=value | key=@file | key=str:.. | key=json:..")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    p.add_argument("--out", default=None, help="write result artifacts to this directory")
    p.add_argument("--out-all", action="store_true", help="with --out: write every step output")
    p.add_argument("--database", action="append", default=[], help="name=URL (SQLAlchemy; extra [sql])")
    p.set_defaults(
        func=lambda a: run_plan_file(
            a.plan, a.input, as_json=a.json, out=a.out, out_all=a.out_all, databases=a.database
        )
    )
