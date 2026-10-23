# ADR-DATABASES: Named database connections for steps

## Status

Proposed.

## Context

- **Artifacts** are run-scoped: key `{run_id}/{entity_key}/{path}`. `ArtifactIndex.latest_per_logical` can find the latest output per entity, but artifacts are not a system of record:
	- Updating one record means re-emitting the whole collection in a new run (a full copy per change).
	- "Latest" is decided by creation time, so a trial run or a failed run overwrites the current state.
	- Values are JSON / bytes blobs; they cannot be queried or aggregated with SQL.
	- There is no delete or correction operation.
- Many flows need a **system of record** that outlives runs: master data, ledgers, state that later runs read and update.
- Steps receive `(inputs, store: RunStore)`. `RunStore` already carries a second store, `configs`, injected by the engine (`NullConfigStore` when absent). The same injection pattern fits databases.

## Decision

### Typical pattern

- The system of record lives in an **external database** (plain SQL tables owned by the domain).
- flowbook **reads → computes → outputs → writes back**. Artifacts hold run intermediates and output files only.

### Core (no new dependency)

- `flowbook.core.databases`:
	- `Database` protocol: `query(sql, params) -> list[dict]` and `execute(statements) -> int` (all statements in one transaction; returns total rowcount).
	- `Databases`: name → `Database` mapping. `get(name)` raises `DatabaseNotConfigured` listing configured names.
- `Engine(databases=...)` injects them; `RunStore.databases` exposes them to steps (`store.databases.get("biz")`). Default is an empty `Databases`, so existing plans are unaffected.
- Connection details (URL, credentials) are given when building the engine and **never appear in plan configs**.

### Extension

- `flowbook.extensions.sqlalchemy.SqlAlchemyDatabase(url_or_engine)` implements `Database` with SQLAlchemy 2.x (`text()` with bound parameters). SQLite connections enable `PRAGMA foreign_keys=ON`.
- Install with `flowbook[sql]` (SQLAlchemy only). SQLite needs no driver; Postgres uses `flowbook[postgres]`.

### Standard steps

| op | inputs | outputs |
|---|---|---|
| `sql_query` | `db`, `sql`, `params` | `rows` (JSON list of dicts), `row_count` |
| `sql_query_df` | `db`, `sql`, `params` | `df` |
| `sql_execute` | `db`, `sql` + `params`, or `statements` (list of `{sql, params}`) | `rowcount` |

- Parameters are always bound (`:name`), never formatted into SQL.
- Query values are normalised to JSON: `Decimal` → `int` when integral else `str`; `date` / `datetime` / `time` → ISO 8601 string; `bytes` → error.

### Lineage

- Steps may return `_lineage` (list of dicts), aggregated like `_warnings` into `RunInfo.lineage` and stored in `results.meta["lineage"]`.
- SQL steps record `{db, op, sql, params, row_count | rowcount}` per call. A run's results show exactly which queries it ran.

## Consequences

- Domains keep their own schema and migrations; flowbook stays schema-agnostic.
- Steps doing I/O against a database are not pure; reproducibility comes from lineage plus domain-side snapshots (e.g. issued documents store a snapshot of what they were computed from).
- Not in scope (later): ref DSL sugar (e.g. `@db.biz/...`), API / UI for databases, schema validation of rows, connection pooling options beyond SQLAlchemy defaults.
