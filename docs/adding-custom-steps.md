# Adding custom steps

This guide shows how to add your own steps (ops) so the engine can run them. The **minimal way** is to write a module and call its `register(registry)` once at startup—no packaging or entry points required. If you prefer to ship steps as an installable package, you can use entry points so they are discovered automatically.

**Listing steps**: `flowbook steps list` lists all registered ops. `flowbook steps show <op_name>` shows docstring, inputs (required/optional), and outputs. See [Plan from steps](steps/plan-from-steps.md) for composing plans from steps.

---

## Minimal: run your register at startup (recommended to start)

No packaging needed. Two pieces: a steps module and a single line in your app startup.

### 1. Write a steps module

Create a Python module (e.g. `my_steps.py`) in your project. Define your op(s) and expose a `register` function.

**Option: use the decorator** (good for one or more ops):

```python
# my_steps.py
from flowbook import step, register_from_steps
from flowbook.core.registry.base_op import BaseOp, BaseInputs, BaseOutputs

@step("my_op")
class MyOp(BaseOp):
    class Inputs(BaseInputs):
        x: int | float

    class Outputs(BaseOutputs):
        out: int | float

    def __call__(self, inputs, store):
        return {"out": inputs["x"] * 2}

register = register_from_steps()
```

**Option: hand-written register** (if you prefer):

```python
# my_steps.py
from flowbook import Registry
from flowbook.core.registry.base_op import BaseOp

class MyOp(BaseOp):
    # ... same as above (Inputs(BaseInputs), Outputs(BaseOutputs)) ...

def register(registry: Registry) -> None:
    registry.register("my_op", MyOp())
```

### 2. Call your register when building the engine

Where you create the engine (script or app startup), build the registry, load built-in steps, then call your register once:

```python
from flowbook import Engine, Registry, discover_steps, InMemoryArtifactsStore
from my_steps import register as my_register

registry = Registry()
discover_steps(registry)   # flowbook built-in steps
my_register(registry)      # your steps

engine = Engine(store=InMemoryArtifactsStore(), registry=registry)
```

That’s it. Add or change steps in `my_steps.py`; the next run will use the updated code. No extra install step.

---

## Optional: package with entry points (for distribution / reuse)

If you want your steps in an installable package and discovered automatically (no explicit `my_register(registry)` in app code), use the `flowbook.steps` entry point group.

1. **Implement steps** in your package (e.g. `my_project/steps/`) with a `register(registry)` function, as above.
2. **Declare the entry point** in your package’s `pyproject.toml`:

   ```toml
   [project.entry-points."flowbook.steps"]
   my_project = "my_project.steps:register"
   ```

3. **Install** your package in the same environment as the app (`pip install -e .` or `uv sync`).
4. **App code** only needs `discover_steps(registry)`; your steps are loaded from the entry point.

After the first install, **code changes** in your step modules are picked up on the next run (editable install). Run install again only if you **change** `pyproject.toml` (e.g. add or edit the entry point).

---

## Inputs and Outputs convention

- **Inputs**: Subclass `BaseModel` (Pydantic). Define fields with types; required/optional is inferred from the schema.
- **Outputs**: Subclass `BaseModel` (Pydantic). Define fields for the returned keys.
- **Config refs**: Use `Field(json_schema_extra={"x-config-type": "input_profile"})` on config ref fields.
- **Docstring**: Add a class docstring; it appears in `flowbook steps show` and API `GET /steps/{op_name}`.

## Tables and issues

**Tables**: pass tabular data as a flowbook table (plain JSON, no pandas) so the step runs in a core-only install. Build and read tables with `flowbook.core.table` (`make_table`, `records`, `require_table`, `column_names`).

**Issues**: return `_issues` (a list of dicts) next to your outputs to report findings. Each issue has `severity` (`error`, `warning` or `review`) and `message`; add any fields you like (`row`, `sheet_row`, `column`, `key`, `rule`). The engine adds `step`, collects them into `RunInfo.issues` and the results meta, and they set the exit code of `flowbook run` (`2` if any error, `1` if only warnings). `_issues` is not stored as an artifact.

```python
from typing import Any

from flowbook import step, register_from_steps
from flowbook.core.registry.base_op import BaseOp, BaseInputs, BaseOutputs
from flowbook.core.runtime.issues import issue
from flowbook.core.table import records, require_table

@step("check_amounts")
class CheckAmountsOp(BaseOp):
    """Flag rows whose amount is negative."""

    class Inputs(BaseInputs):
        table: dict[str, Any]

    class Outputs(BaseOutputs):
        count: int

    def __call__(self, inputs, store):
        t = require_table(inputs["table"])
        src = t.get("source_rows") or []
        found = [
            issue("error", f"negative amount: {r['amount']}", row=i, sheet_row=src[i] if src else None, column="amount")
            for i, r in enumerate(records(t))
            if r["amount"] is not None and r["amount"] < 0
        ]
        return {"count": len(found), "_issues": found}

register = register_from_steps()
```

Keep steps that need pandas or another optional dependency in a separate module, and register it only when its import succeeds. flowbook's built-in steps do the same: modules whose dependency is missing are skipped at discovery (`SKIPPED_STEP_MODULES`).

---

## Summary

| Approach              | Packaging / install | Entry point | What you do at runtime                          |
|-----------------------|--------------------|-------------|--------------------------------------------------|
| **Minimal (recommended)** | None               | None        | `discover_steps(registry)` then `my_register(registry)` |
| **Package + entry point** | Yes, then install  | Yes in pyproject.toml | `discover_steps(registry)` only                  |

Start with the minimal approach; move to entry points when you need a reusable, installable package.
