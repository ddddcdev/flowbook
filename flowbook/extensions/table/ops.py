"""
Table validation and diff. Pure Python (no pandas / openpyxl).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from flowbook.core.runtime.issues import count_issues, issue
from flowbook.core.table import (
    column_names,
    make_table,
    require_table,
    row_key,
)

MAX_ISSUES_PER_RULE = 200


def _cell_conforms(v: Any, t: str) -> bool:
    if v is None:
        return True
    try:
        if t == "string":
            return isinstance(v, str)
        if t == "integer":
            return isinstance(v, int) and not isinstance(v, bool)
        if t == "number":
            return isinstance(v, int | float) and not isinstance(v, bool)
        if t == "boolean":
            return isinstance(v, bool)
        if t in ("decimal", "date", "datetime"):
            if not isinstance(v, str):
                return False
            if t == "decimal":
                from decimal import Decimal

                Decimal(v)
            elif t == "date":
                import datetime as dt

                dt.date.fromisoformat(v)
            else:
                import datetime as dt

                dt.datetime.fromisoformat(v)
            return True
    except Exception:
        return False
    return True


def validate_table(table: Mapping[str, Any], rules: Sequence[Mapping[str, Any]] = ()) -> list[dict[str, Any]]:
    """Validate a table. Returns issues (see flowbook.core.runtime.issues).

    Always checked (severity error): cell type conformance, non-nullable columns, primary key
    not null and unique.

    rules: list of {"type": ..., "severity": "error"|"warning"|"review" (default error), ...}
      - required_columns: {"columns": [...]}
      - not_null:         {"columns": [...]}
      - unique:           {"columns": [...]}  (combination)
      - allowed:          {"column": c, "values": [...]}
      - pattern:          {"column": c, "pattern": regex}  (full match, strings only)
      - range:            {"column": c, "min": x, "max": y}  (numbers / ISO strings)
      - row_count:        {"min": n, "max": m}
    """
    t = require_table(table)
    names = column_names(t)
    cols = t["columns"]
    rows = t["rows"]
    pk = list(t.get("primary_key") or [])
    issues: list[dict[str, Any]] = []

    src_rows = t.get("source_rows")
    if not (isinstance(src_rows, list) and len(src_rows) == len(rows)):
        src_rows = None

    def disp(r: int) -> int:
        """Row number for messages: sheet row when known, else 1-based data row."""
        return src_rows[r - 1] if src_rows is not None and 1 <= r <= len(src_rows) else r

    def add(sev: str, rule: str, message: str, budget: list[int], **fields: Any) -> None:
        if budget[0] <= 0:
            return
        budget[0] -= 1
        r = fields.get("row")
        if src_rows is not None and isinstance(r, int) and 1 <= r <= len(src_rows):
            fields["sheet_row"] = src_rows[r - 1]
        issues.append(issue(sev, message, rule=rule, **fields))

    def key_of(row: Sequence[Any]) -> dict[str, Any] | None:
        return dict(zip(pk, row_key(t, row), strict=True)) if pk else None

    # built-in: types / nullability
    b = [MAX_ISSUES_PER_RULE]
    for r_i, row in enumerate(rows, start=1):
        for c_i, c in enumerate(cols):
            v = row[c_i]
            if v is None and not c.get("nullable", True):
                add("error", "nullable", f"{c['name']} is empty", b, row=r_i, column=c["name"], key=key_of(row))
            elif not _cell_conforms(v, c["type"]):
                add(
                    "error",
                    "type",
                    f"{c['name']}={v!r} is not {c['type']}",
                    b,
                    row=r_i,
                    column=c["name"],
                    key=key_of(row),
                )
    # built-in: primary key
    if pk:
        b = [MAX_ISSUES_PER_RULE]
        seen: dict[tuple[Any, ...], int] = {}
        for r_i, row in enumerate(rows, start=1):
            k = row_key(t, row)
            if any(v is None for v in k):
                add("error", "primary_key", f"primary key {pk} has empty value", b, row=r_i, key=key_of(row))
                continue
            if k in seen:
                add(
                    "error",
                    "primary_key",
                    f"duplicate primary key {dict(zip(pk, k, strict=True))} (first at row {disp(seen[k])})",
                    b,
                    row=r_i,
                    key=key_of(row),
                )
            else:
                seen[k] = r_i

    for rule in rules:
        rt = str(rule.get("type", ""))
        sev = str(rule.get("severity", "error"))
        b = [MAX_ISSUES_PER_RULE]
        if rt == "required_columns":
            for c in rule.get("columns", []):
                if c not in names:
                    add(sev, rt, f"required column missing: {c}", b, column=c)
            continue
        if rt == "row_count":
            n = len(rows)
            if "min" in rule and n < rule["min"]:
                add(sev, rt, f"row count {n} < {rule['min']}", b)
            if "max" in rule and n > rule["max"]:
                add(sev, rt, f"row count {n} > {rule['max']}", b)
            continue
        target = list(rule.get("columns") or ([rule["column"]] if "column" in rule else []))
        absent = [c for c in target if c not in names]
        if absent:
            add("error", rt or "rule", f"rule refers to unknown columns: {absent}", b)
            continue
        idx = [names.index(c) for c in target]
        if rt == "not_null":
            for r_i, row in enumerate(rows, start=1):
                for c, i in zip(target, idx, strict=True):
                    if row[i] is None:
                        add(sev, rt, f"{c} is empty", b, row=r_i, column=c, key=key_of(row))
        elif rt == "unique":
            seen2: dict[tuple[Any, ...], int] = {}
            for r_i, row in enumerate(rows, start=1):
                k = tuple(row[i] for i in idx)
                if all(v is None for v in k):
                    continue
                if k in seen2:
                    add(
                        sev,
                        rt,
                        f"duplicate {dict(zip(target, k, strict=True))} (first at row {disp(seen2[k])})",
                        b,
                        row=r_i,
                        key=key_of(row),
                    )
                else:
                    seen2[k] = r_i
        elif rt == "allowed":
            allowed = list(rule.get("values", []))
            for r_i, row in enumerate(rows, start=1):
                v = row[idx[0]]
                if v is not None and v not in allowed:
                    add(
                        sev,
                        rt,
                        f"{target[0]}={v!r} not in allowed values",
                        b,
                        row=r_i,
                        column=target[0],
                        key=key_of(row),
                    )
        elif rt == "pattern":
            rx = re.compile(str(rule["pattern"]))
            for r_i, row in enumerate(rows, start=1):
                v = row[idx[0]]
                if v is not None and not rx.fullmatch(str(v)):
                    add(
                        sev,
                        rt,
                        f"{target[0]}={v!r} does not match {rule['pattern']}",
                        b,
                        row=r_i,
                        column=target[0],
                        key=key_of(row),
                    )
        elif rt == "range":
            lo, hi = rule.get("min"), rule.get("max")
            ctype = cols[idx[0]]["type"]
            for r_i, row in enumerate(rows, start=1):
                v = row[idx[0]]
                if v is None:
                    continue
                cmp_v: Any = float(v) if ctype == "decimal" else v
                try:
                    bad = (lo is not None and cmp_v < lo) or (hi is not None and cmp_v > hi)
                except TypeError:
                    bad = True
                if bad:
                    add(
                        sev,
                        rt,
                        f"{target[0]}={v!r} out of range [{lo}, {hi}]",
                        b,
                        row=r_i,
                        column=target[0],
                        key=key_of(row),
                    )
        else:
            add("error", "rule", f"unknown rule type: {rt!r}", b)
    return issues


def issues_report(issues: list[dict[str, Any]]) -> dict[str, Any]:
    counts = count_issues(issues)
    return {"ok": counts["error"] == 0, "counts": counts, "issues": issues}


def issues_table(issues: list[dict[str, Any]]) -> dict[str, Any]:
    cols = ["severity", "rule", "row", "sheet_row", "column", "key", "message"]
    rows = []
    for i in issues:
        k = i.get("key")
        rows.append(
            [
                i.get("severity"),
                i.get("rule"),
                i.get("row"),
                i.get("sheet_row"),
                i.get("column"),
                ", ".join(f"{a}={b}" for a, b in k.items()) if isinstance(k, dict) else None,
                i.get("message"),
            ]
        )
    return make_table(
        [{"name": c, "type": "integer" if c in ("row", "sheet_row") else "string"} for c in cols], rows, name="issues"
    )


def diff_tables(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    key: Sequence[str] | None = None,
    compare_columns: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Match rows by key and report added / removed / changed rows.

    key defaults to after.primary_key (then before.primary_key). compare_columns defaults to
    the columns present in both tables, minus the key.
    """
    b = require_table(before, "before")
    a = require_table(after, "after")
    k = list(key or a.get("primary_key") or b.get("primary_key") or [])
    if not k:
        raise ValueError("diff needs a key (pass key or set primary_key on the tables)")
    bn, an = column_names(b), column_names(a)
    for side, names in (("before", bn), ("after", an)):
        miss = [c for c in k if c not in names]
        if miss:
            raise ValueError(f"key columns missing in {side}: {miss}")
    cmp_cols = list(compare_columns) if compare_columns else [c for c in an if c in bn and c not in k]

    def index(t: Mapping[str, Any], names: list[str], label: str) -> dict[tuple[Any, ...], dict[str, Any]]:
        out: dict[tuple[Any, ...], dict[str, Any]] = {}
        ki = [names.index(c) for c in k]
        for row in t["rows"]:
            kk = tuple(row[i] for i in ki)
            if kk in out:
                raise ValueError(f"duplicate key {dict(zip(k, kk, strict=True))} in {label}")
            out[kk] = dict(zip(names, row, strict=True))
        return out

    bi, ai = index(b, bn, "before"), index(a, an, "after")
    added = [ai[kk] for kk in ai if kk not in bi]
    removed = [bi[kk] for kk in bi if kk not in ai]
    changed = []
    unchanged = 0
    for kk, arow in ai.items():
        brow = bi.get(kk)
        if brow is None:
            continue
        ch = {c: {"before": brow.get(c), "after": arow.get(c)} for c in cmp_cols if brow.get(c) != arow.get(c)}
        if ch:
            changed.append({"key": dict(zip(k, kk, strict=True)), "changes": ch})
        else:
            unchanged += 1
    return {
        "kind": "flowbook.table_diff",
        "key": k,
        "compare_columns": cmp_cols,
        "counts": {"added": len(added), "removed": len(removed), "changed": len(changed), "unchanged": unchanged},
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def diff_table(diff: Mapping[str, Any]) -> dict[str, Any]:
    """Flatten a diff into a table: change, key columns..., column, before, after."""
    k = list(diff["key"])
    rows: list[list[Any]] = []

    def s(v: Any) -> Any:
        return None if v is None else str(v)

    for r in diff["added"]:
        rows.append(["added", *[s(r.get(c)) for c in k], None, None, None])
    for r in diff["removed"]:
        rows.append(["removed", *[s(r.get(c)) for c in k], None, None, None])
    for c in diff["changed"]:
        for col, v in c["changes"].items():
            rows.append(["changed", *[s(c["key"].get(x)) for x in k], col, s(v["before"]), s(v["after"])])
    cols = ["change", *k, "column", "before", "after"]
    if len(set(cols)) != len(cols):
        cols = ["change", *[f"key_{c}" for c in k], "column", "before", "after"]
    return make_table(cols, rows, name="diff", encode=False)
