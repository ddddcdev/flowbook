# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

## [0.1.0a11] - 2026-11-05

### Added

- **Databases**: named database connections injected into runs (`Engine(databases=Databases({...}))`, `RunStore.databases`). Typical pattern: the system of record lives in an external database; flowbook reads, computes, outputs and writes back. See `docs/adr/ADR-DATABASES.md`.
- **SQL steps**: `sql_query` (rows as JSON), `sql_query_df` (DataFrame), `sql_execute` (one transaction; `sql` or `statements`). Parameters are always bound.
- **SqlAlchemyDatabase** (`flowbook.extensions.sqlalchemy`, extra `flowbook[sql]`): SQLite / Postgres via SQLAlchemy; SQLite enables foreign keys.
- **Run lineage**: steps may return `_lineage`; aggregated into `RunInfo.lineage` and `results.meta["lineage"]` (SQL steps record each call).
- **Minimal install runs plans**: with only `pydantic` (no pandas), plans over JSON / bytes / tables now run. Step modules whose optional dependency is missing are skipped at discovery (`flowbook.core.registry.extensions.SKIPPED_STEP_MODULES`) instead of failing.
- **Value serializers** (`flowbook.core.artifacts.serializers`): how a step output kind is stored is now a registry (entry point group `flowbook.serializers`). Order: bytes → registered kinds → JSON.
- **Extension methods** (`flowbook.core.extension_methods`, entry point group `flowbook.methods`): extensions add methods to core stores / `RunSession`. `put_df` / `get_df` / `put_input_df` come from the pandas extension this way.
- **Table type** (`flowbook.core.table`): JSON tabular value `{"kind": "flowbook.table", "columns": [{name, type, nullable}], "primary_key", "rows"}`; dates ISO 8601, NUMERIC as string, empty as null. Content type `application/vnd.flowbook.table+json`.
- **Table steps**: `table_read_excel` / `table_write_excel` (openpyxl only: header row, skip sample rows, exclude rows, select / rename / type columns, read all as string; one sheet = one table), `table_validate` (types, nullability, primary key, rules: required_columns / not_null / unique / allowed / pattern / range / row_count), `table_diff` (match by key: added / removed / changed), `table_to_df` / `df_to_table`, `sql_query_table`.
- **Validation issues**: steps may return `_issues` (`severity`: error / warning / review). Aggregated into `RunInfo.issues`, `results.meta["issues"]`, and API run responses (`issues`, `exit_code`).
- **`flowbook run --plan <file.json> --input key=value ... [--json] [--out DIR]`**: run a plan locally (in-memory store), also without `flowbook[dev]`. Inputs: `key=@file` (bytes), `key=str:..`, `key=json:..`. Exit codes: 0 ok, 1 warnings, 2 validation error / failed, 3 invalid input.
- **Extras** `[table]` (openpyxl) and `[pandas]`.
- `read_excel_table`: `dtype` (`"str"` or `{column: dtype}`) and `skip_rows_after_header`. Defaults unchanged.
- `lookup_table`: lookup artifacts may be tables. `GET /artifacts/{key}/as_excel`: tables are written with openpyxl.
- CI: `minimal` job runs `tests/minimal` without pandas.
- **`POST /run`** (API): run an inline plan with file inputs (multipart; same model as `flowbook run`). Works with the in-memory store. Response includes per-output `content_types`.
- **React UI prototype** (`ui/`): Run / Artifacts / Steps over the API. Candidate replacement for the Streamlit UI.

### Changed

- **`flowbook doctor`** checks `table` (openpyxl) and `pandas` separately and suggests those extras instead of `excel`.
- `put_df` / `get_df` are no longer part of the core `ArtifactsStore` protocol; core stores, `DefaultRunStore` and `RunSession` get them from the pandas extension (`flowbook.extensions.dataframe`) when pandas is installed. Runtime calls behave as before with `[excel]` / `[postgres]` / `[full]`. Code typed against the protocol needs `getattr` or a concrete store type for the type checker.
- `RunSession.put_input_value(name, value)` (any kind) and `RunSession.get_any(key)` added; `put_input_df` stays (pandas extension).
- `sql` step module no longer needs pandas; `sql_query_df` is registered only when pandas is installed.

### Breaking

( none at runtime with pandas installed; Streamlit UI not covered )

## [0.1.0a10] - 2026-03-23

### Added

- **Streamlit Configs tab**: AI Edit section (expander) with spec_text new/current tabs, model selector, Run AI Edit button. Spec (JSON) refreshes after apply. Planner context from AI Edit tab dry run used when available.
- **AI Edit model**: Configurable OpenAI model via UI/API (default gpt-4o). Options: gpt-4o, gpt-4o-mini, gpt-4-turbo, gpt-4.
- **Package metadata**: `[project.urls]` (Homepage, Repository, Documentation, Bug Tracker), keywords (ai, ai-friendly, llm), package.json author/license aligned.

### Changed

- **AI Edit tab caption**: Notes that Configs tab also supports AI Edit with planner context.

## [0.1.0a9] - 2026-03-08

### Added

- **Config CRUD API**: `POST /configs` (create), `PUT /configs/{config_type}/{config_name}` (upsert), `POST /configs/{config_type}/{config_name}/activate`, `POST /configs/{config_type}/{config_name}/deactivate`. Optional `spec_text` in create/update for AI edit flow.
- **POST /configs/ai-edit**: AI-driven config edit. Body: `config_type`, `config_name`, `spec_text`. Uses `ai_config` step (requires OPENAI_API_KEY, `flowbook[ai]`).
- **ai_config step**: Edit config spec via natural language. Inputs: `spec_text`, `config_type`, `config_name`, optional `context`. Writes spec and spec_text to ConfigStore. See `flowbook/docs/ai-config-guide.md`, ADR-AI-CONFIG-PROMPT-PAYLOAD.
- **update_config step**: Write config spec (and optional spec_text) to ConfigStore. Used by AI edit flow.
- **Spec validation**: `put_spec` enforces validation via `validate_spec`.
- **Config document**: Configs store optional `spec_text` (user/AI-maintained; returned by GET config, used by ai-edit).
- **chat_completion step**: Single-turn OpenAI chat completion. Uses OPENAI_API_KEY.
- **hello_ai step**: OpenAI API demo (optional).
- **POST /chat**: Chat API endpoint.
- **Streamlit Chat**: Chat tab with demo context.
- **Step and config self-description (for AI / tooling)**:
  - **OpSpec**: `input_schema`, `output_schema` (name, type, required per field). `config_refs` (input_key → config_type). Removed redundant `required_inputs`/`optional_inputs`/`output_keys` from output.
  - **Config introspect**: `flowbook/core/configs/introspect.py`. `get_config_type_schema(config_type)` returns doc, fields, `item_schema` (KindRule, DateRule, ResultArtifactSpec), `plan_structure` (plan steps), `nested_types`.
  - **API**: `GET /configs/schema/{config_type}`, `GET /configs/index`, `GET /steps/index`. Steps index includes `input_schema`, `output_schema`, `config_refs`.
  - **CLI**: `flowbook steps index`, `flowbook steps show <op>`, `flowbook configs index`, `flowbook configs schema <config_type>`.
  - **Docs**: `flowbook/docs/ai-config-guide.md` (AI config creation workflow), `flowbook/docs/steps-index.md`, `flowbook/docs/config-schema.md`.
  - **Streamlit Steps tab**: Input/Output schema display, config_refs.
  - **package.json**: `lint:fix`, `ci:fix` (ruff --fix).
- **.env.example**: `OPENAI_API_KEY`, `FLOWBOOK_AI_LOG_PROMPT` (optional; for ai_config/chat_completion and prompt logging).

### Changed

- **Registry**: InputsBase/OutputsBase → BaseInputs/BaseOutputs (Pydantic). Removed `flowbook/core/registry/spec.py`.
- **Steps**: All steps migrated to BaseInputs/BaseOutputs. Added concise docstrings.
- **Executor**: Skip persisting None outputs (fixes result_artifacts 404 when plan has no result_artifacts).
- **CI**: Lint, typecheck, test fixes (concat_df, lookup_table, introspect, etc.).

### Breaking

- **Config API and store**: `kind`/`name` → `config_type`/`config_name` in API paths (`/configs/{config_type}/{config_name}`), query params (`GET /configs?config_type=` replaces `?kind=`), request/response bodies, and configs table columns. Migrate clients and DB (column rename or new schema).

## [0.1.0a8] - 2026-03-03

### Added

- **API warnings**: `RunResponse.warnings` added. POST /import, POST /export, POST /export/from_artifact return `check_warn` (and other step `_warnings`) aggregated in response. When upserting results, warnings are merged into `meta.warnings`; GET /results and /latest_results return them via `meta`.
- **results.meta**: `meta` JSONB column on results table. `create_run(meta=)` accepts optional meta dict. Import API passes `inputs.meta` to `create_run`.
- **EntityPlanMap**: Renamed config kind `Routing` → `EntityPlanMap`. Config dir `routing/` → `entity_plan_maps/`. `InputProfile.entity_plan_map_name` selects which map to use (default: `"default"`).
- **InputProfile.inspect_step_name**: Required. Select inspect step (`inspect_excel_bytes_v2` or `inspect_filename`). No inference from `date_rule`.
- **kind_rule.plan_name**: When a kind_rule has `plan_name`, use it directly; else resolve from EntityPlanMap.
- **match_mode**: `InputProfile.match_mode` and `KindRule.match_mode` (`"start"` | `"search"`). `"search"` uses `re.search`; default `"start"` uses `re.match`.
- **GET /configs?kind=**: Optional `kind` query parameter to filter config list (e.g. `?kind=input_profile`).
- **GET /configs?inspectable=true**: When `kind=input_profile`, return only profiles with `inspect_step_name`. Inspect tab uses this to avoid region-only profiles (e.g. `detail_region`).
- **Streamlit**: Inspect tab uses selectbox populated from `GET /configs?kind=input_profile`. Two demo profiles: `demo_excel_inspect` (Excel, file required), `demo_csv_inspect` (CSV, filename only). entity_key from inspect result uses `detected_kind` (entity_key = kind).

### Changed

- **entity_key = kind**: Demo configs use `demo/excel`, `demo/detail`, `demo/csv` as kinds. EntityPlanMap maps these to plans. Date passed via inputs, not entity_key.
- **Entity seed**: demo/detail, demo/csv added to schema, initdb, db reset. Aligned with EntityPlanMap.
- **Streamlit Import**: When selecting an inspect result, entity_key is `detected_kind` (not `effective_date/detected_kind`).

### Breaking

- **EntityPlanMap**: Config kind `Routing` → `EntityPlanMap`. Config dir `routing/` → `entity_plan_maps/`. Migrate config dir and update kind references.
- **InputProfile.inspect_step_name**: Now required. No inference from `date_rule`. Existing profiles must add `inspect_step_name` explicitly.

## [0.1.0a7] - 2026-03-02

### Added

- **API extensions**: `flowbook.api` entry point and `discover_api_extensions(app)` for third-party routers (same pattern as `flowbook.cli`).
- **Inspect API**: `inspect_filename` step (filename-only kind detection with `plan_name` from Routing). `inspect_excel_bytes_v2` now returns `plan_name`.
- **Inspect API**: Profile-based behavior—`date_rule` present → `inspect_excel_bytes_v2` (file required); else → `inspect_filename` (file optional, `filename` Form).
- **Import API**: `read_csv_bytes` step and `import_csv` plan. CSV support via `src_csv_bytes`.
- **Import API**: Generic `inputs` (JSON Form). File type by extension: `.csv` → `src_csv_bytes`, `.xlsx`/`.xls` → `src_excel_bytes`.
- **Export API**: `ExportRequest.inputs` and `/export/from_artifact` `plan_name` + `inputs` for extensibility.
- **Streamlit**: Inspect tab—xlsx/xls/csv, optional file, `input_profile_name`, filename input. Import tab—`plan_name`, `inputs` JSON, "Apply from Inspect" flow linking.

### Changed

- **Inspect API**: `file` optional when profile has no `date_rule`. `filename` Form required when file omitted.
- **Import API**: All params (`entity_key`, `sheet_name`, etc.) moved into `inputs` JSON.
- **Export API**: `plan_name` and `inputs` added to `/export/from_artifact` (defaults preserve existing behavior).

### Breaking

- Renamed `template_name` → `plan_name` (API, inspect result, routing).
- Renamed `plan_from_template` → `load_plan` step.
- Renamed `PlanTemplate` → `Plan` (config kind `plan`). Config dir `templates/` → `plans/`.
- Renamed InputProfile `source` → `demo_excel_inspect`.

[0.1.0a10]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a10
[0.1.0a9]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a9
[0.1.0a8]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a8
[0.1.0a7]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a7

## [0.1.0a6] - 2026-03-01

### Added

- **Entities API**: `GET /entities` lists registered entities (entity_key, meta, created_at, updated_at). Postgres only.
- **Entities tab**: Streamlit UI tab for entities (before Configs). Displays entity_key, display_name, desc.
- **Entity seed**: `desc` added to meta for demo, demo/excel in schema, initdb, and db reset.

### Changed

- **artifacts_store**: Skip entity_keys containing `:` in upsert_entity (e.g. artifact:input).
- **hands-on**: `--run-through` / `-y` now runs reset_db for consistent state (entities reset).
- **Streamlit**: About popover with demo flow and file path; Results/Export download guidance; entity_key selectbox help.
- **Streamlit**: Tab order Health, Inspect, Import, Export, Results, Artifacts, Entities, Configs, Steps.

## [0.1.0a5] - 2026-02-28

### Added

- **Chore**: Migrate from Poetry to uv.

### Changed

- **Streamlit UI**: Tab order: Inspect, Import, Export, Artifacts, Entity runs, Configs, Steps. Export tab moved right of Import.
- **Streamlit UI**: Remove Download tab; keep download button in artifact preview for octet-stream.
- **Streamlit UI**: Meta hidden when empty `{}`; JSON value always expanded.
- **Streamlit UI**: Entity runs and Artifacts DataFrames sorted by `created_at` ascending.
- **API**: `entity_key`, `artifact_path` in ArtifactEntry; `result_artifacts` scalar normalization.

### Fixed

- **Streamlit runner**: Require pyproject.toml for repo root (avoids site-packages being mistaken, .venv-ui in deep paths, WSL/Windows 260-char limit).
- **Streamlit runner**: Two-stage pip install to avoid KeyError during editable build.
- **Streamlit runner**: Use flowbook.__file__ for app_path when not in repo (avoids ModuleNotFoundError for streamlit/requests in main venv).
- **Docker**: Pin setuptools<69 before pip install (pkg_resources removed in 69+).
- **Docker**: Two-stage Streamlit install; add .dockerignore.
- **Excel io**: ExcelEngine Literal type for pyright read_excel compatibility.

### Documentation

- **infra**: Add README for flowbook vs project usage (flowbook-demo, etc.).

## [0.1.0a4] - 2026-02-25

### Added

- **Step introspection**: `GET /steps`, `GET /steps/{op_name}` API; `flowbook steps list`, `flowbook steps show <op_name>` CLI; Streamlit Steps tab. See [Plan from steps](docs/steps/plan-from-steps.md).
- **result_artifacts**: Optional `result_artifacts` in plan config; JSON schema `result_artifacts_json`. If absent, derived from last step's first output.
- **DB init**: `flowbook db init` for first-time schema creation (requires `FLOWBOOK_DB_RESET=1`).
- **DB compose**: `flowbook db up` / `flowbook db down` for Postgres via Docker Compose.
- **Docker**: `flowbook api up/down`, `flowbook streamlit up/down`; infra Dockerfiles for cloud deploy.

### Changed

- **read_excel_detect_region**: Refactored to df-based region extraction; supports .xlsx and .xls (engine from filename).
- **hands-on**: Removed Japanese from demo data; added result_artifacts examples.
- **Streamlit**: Altair 5 compatibility; venv fix.

### Documentation

- **README**: Native-first; cloud-ready Docker instructions.

## [0.1.0a3] - 2026-02-23

### Added

- **entity_key + entity_runs**: Replaced namespace with entity_key. `create_run(entity_key=)`, `exec_plan(plan_config=)`. Artifacts scoped by (run_id, entity_key). `entity_runs` table for canonical result per (run_id, entity_key).
- **Artifacts composite PK**: artifacts table uses (run_id, entity_key, path) as primary key; key format `{run_id}/{entity_key}/{path}`. Inputs use `run_id//input/{name}`.

### Removed

- **namespace / namespace_prefix**: Fully removed from ArtifactIndex, artifacts store, and run.

### Changed

- **ArtifactIndex**: `namespace_prefix` → `entity_key` in IndexRow and protocol.
- **RunContext**: Added required `entity_key` field.
- **Engine**: `prepare()` removed; use `create_run(entity_key=)` with context manager.
- **RunSession**: `exec(pipeline_config=)` → `exec_plan(plan_config=)`; `exec_with_plan_once` → `exec_with_planner_once`.
- **ADR-ARTIFACT-NAMESPACE**: Superseded. ADR-ARTIFACT-INDEX updated for entity_key.

## [0.1.0a2] - 2026-02-19

### Added

- **Runtime**: Ref DSL (`@ref`, `@ref.path`) and resolver for step inputs; step `_warnings` aggregated into `RunInfo.warnings`.
- **Steps**: Generic DataFrame ops—`merge_df`, `aggregate_df`, `concat_df`, `lookup_table`, `conditional_update`, `check_warn`; `load_artifact_df`, `read_excel_detect_region` (region-based Excel import).
- **Mapping**: `filter_rows` extended with `engine=python`; `expr_df` op.
- **Postgres**: `runs` table; artifact index merged into `artifacts` table.
- **Extensions/API**: Moved to `flowbook.extensions.api`; `/configs` list endpoint; `/export` Form params; `/artifacts/{key}/as_excel`; import params for template, sheet, region.
- **Extensions/UI**: Streamlit demo app (`flowbook streamlit`). Uses separate venv for pandas compatibility.
- **CLI**: Single `flowbook` command; Typer (db, hands-on, fixture, streamlit, artifacts) when `flowbook[dev]` installed. `flowbook.cli` entry point for third-party subcommands. See [Adding custom CLI](docs/adding-custom-cli.md). `flowbook verify` (pypi, wheel) for release checks, available only when run from repo.
- **Configs**: `configs/` layout (input_profiles, mappings, templates, routing) with JSON seeding.

### Changed

- **CLI**: `flowbook-dev` removed. Scripts (reset_db, seed, hands_on, fixture, streamlit) moved into `flowbook.extensions.cli`; invoked via `flowbook db`, `flowbook hands-on`, etc.
- **API**: Layout changed from `apps/api/` to `flowbook/extensions/api/`.

### Removed

- `scripts/` directory (reset_db.py, seed_*.py, hands_on.sh, run_streamlit.sh, verify_*.sh); replaced by `flowbook` subcommands.

### Fixed

- Streamlit/pandas version conflict: removed `ui` extra; `flowbook streamlit` creates `.venv-ui` and runs there.

### Documentation

- ADRs and ref/path grammar spec. Run instructions, reset_db safety (FLOWBOOK_DB_RESET=1).

## [0.1.0a1] - 2026-02-13

### Added

- Minimal public API: `Engine`, `Registry`, `RunSession`, `register_steps`, `discover_steps`, `step`, `register_from_steps`, `UnknownOp`, stores, `__version__`.
- Step discovery via entry points: `flowbook.steps` group; built-in steps and third-party packages register the same way. `discover_steps(registry)` loads all; `register_steps(registry, package=...)` for a single package.
- Optional `@step("name")` decorator and `register_from_steps()` to reduce boilerplate; all built-in steps use them.
- User guide: [Adding custom steps](docs/adding-custom-steps.md) (minimal: runtime register; optional: package with entry point).
- Core package is dependency-light and import-safe (no pandas/openpyxl/psycopg/fastapi at import time).
- Extensions under `flowbook.extensions`: Excel (io, mapping), Postgres (artifacts_store, config_store), steps, FastAPI shell.
- CLI: `flowbook --version`, `flowbook doctor` (stdlib argparse). Doctor reports Python/OS/flowbook version and suggests extras for missing extensions.
- Optional extras: `excel`, `postgres`, `fastapi`, `full` (all three), `dev` (typer, rich, httpx).
- Dev CLI: `flowbook-dev` (Typer) with `--version` and `doctor`; requires `pip install "flowbook[dev]"`.
- Console scripts: `flowbook`, `flowbook-dev`. Entry point: `flowbook.steps` → `flowbook.core.registry.extensions:register_steps`.
- Layout: `flowbook/core/` for engine, registry, runtime, configs, artifacts; `flowbook/extensions/` for Excel, Postgres, FastAPI, steps.
- Version from `importlib.metadata.version("flowbook")` with fallback.

[0.1.0a6]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a6
[0.1.0a5]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a5
[0.1.0a4]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a4
[0.1.0a3]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a3
[0.1.0a2]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a2
[0.1.0a1]: https://github.com/ddddcdev/flowbook/releases/tag/v0.1.0a1
