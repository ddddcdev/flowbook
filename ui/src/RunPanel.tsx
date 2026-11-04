import { useMemo, useState } from "react";
import { ApiError, externalRefs, runPlan, type Issue, type RunResponse } from "./api";
import ArtifactView from "./ArtifactView";

const SAMPLE = JSON.stringify(
  {
    steps: [
      { name: "read", op: "table_read_excel", inputs: { data: "@src", header_row: 1, primary_key: [] } },
      { name: "check", op: "table_validate", inputs: { table: "@read/table", rules: [] } },
      { name: "export", op: "table_write_excel", inputs: { sheets: { data: "@read/table", issues: "@check/issues" } } },
    ],
  },
  null,
  2,
);

const EXIT_LABEL: Record<number, string> = {
  0: "ok",
  1: "warnings",
  2: "validation error / failed",
  3: "invalid input",
};

function IssueList({ issues }: { issues: Issue[] }) {
  if (!issues.length) return null;
  return (
    <table className="grid issues">
      <thead>
        <tr>
          <th>severity</th>
          <th>step</th>
          <th>rule</th>
          <th>row</th>
          <th>column</th>
          <th>message</th>
        </tr>
      </thead>
      <tbody>
        {issues.map((i, n) => (
          <tr key={n} className={`sev-${i.severity}`}>
            <td>{i.severity}</td>
            <td>{i.step}</td>
            <td>{i.rule}</td>
            <td>{i.sheet_row ?? i.row ?? ""}</td>
            <td>{i.column}</td>
            <td>{i.message}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function RunPanel() {
  const [plan, setPlan] = useState(SAMPLE);
  const [inputs, setInputs] = useState("{}");
  const [files, setFiles] = useState<Record<string, File | null>>({});
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<RunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<{ key: string; type?: string } | null>(null);

  const refs = useMemo(() => externalRefs(plan), [plan]);
  const planValid = useMemo(() => {
    try {
      JSON.parse(plan);
      return true;
    } catch {
      return false;
    }
  }, [plan]);
  const literalInputs = useMemo(() => {
    try {
      const v = JSON.parse(inputs || "{}");
      return v && typeof v === "object" ? Object.keys(v) : [];
    } catch {
      return [];
    }
  }, [inputs]);

  const loadPlanFile = async (f: File | undefined) => {
    if (f) setPlan(await f.text());
  };

  const submit = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    setOpen(null);
    try {
      const fileList = Object.entries(files)
        .filter(([, f]) => f)
        .map(([name, file]) => ({ name, file: file as File }));
      setResult(await runPlan(plan, inputs, fileList));
    } catch (e) {
      setError(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e));
    } finally {
      setBusy(false);
    }
  };

  const counts = result
    ? (["error", "warning", "review"] as const).map((s) => [s, result.issues.filter((i) => i.severity === s).length] as const)
    : [];

  return (
    <div className="run">
      <section className="card">
        <div className="row">
          <h2>Plan</h2>
          <label className="file">
            load JSON…
            <input type="file" accept=".json,application/json" onChange={(e) => loadPlanFile(e.target.files?.[0])} />
          </label>
        </div>
        <textarea
          className={`code ${planValid ? "" : "invalid"}`}
          value={plan}
          spellCheck={false}
          rows={14}
          onChange={(e) => setPlan(e.target.value)}
        />
      </section>

      <section className="card">
        <h2>Inputs</h2>
        {refs.length === 0 && <div className="muted">The plan needs no external inputs.</div>}
        {refs.map((r) => (
          <div key={r} className="input-row">
            <code>@{r}</code>
            {literalInputs.includes(r) ? (
              <span className="muted">set in values below</span>
            ) : (
              <input type="file" onChange={(e) => setFiles({ ...files, [r]: e.target.files?.[0] ?? null })} />
            )}
          </div>
        ))}
        <label className="muted">Values (JSON object; for non-file inputs)</label>
        <textarea className="code" rows={3} value={inputs} spellCheck={false} onChange={(e) => setInputs(e.target.value)} />
        <button className="primary" disabled={busy || !planValid} onClick={submit}>
          {busy ? "Running…" : "Run"}
        </button>
      </section>

      {error && <section className="card error">{error}</section>}

      {result && (
        <section className="card">
          <div className="row">
            <h2>Result</h2>
            <span className={`badge status-${result.status}`}>{result.status}</span>
            <span className={`badge exit-${result.exit_code}`}>
              exit {result.exit_code} · {EXIT_LABEL[result.exit_code] ?? ""}
            </span>
            {counts.map(([s, n]) => (
              <span key={s} className={`badge sev-${s}`}>
                {s} {n}
              </span>
            ))}
          </div>
          <div className="muted">run {result.run_id}</div>
          {result.errors.map((e, i) => (
            <div key={i} className="error">
              {e}
            </div>
          ))}
          {result.warnings.map((w, i) => (
            <div key={i} className="warning">
              {w}
            </div>
          ))}
          <IssueList issues={result.issues} />
          <h3>Steps</h3>
          <ul className="steps">
            {result.steps.map((s) => (
              <li key={s.name}>
                <span className={`badge status-${s.status}`}>{s.status}</span> <b>{s.name}</b>
                {s.error && <span className="error"> {s.error}</span>}
                <span className="outputs">
                  {Object.entries(s.outputs).map(([name, key]) => (
                    <button
                      key={name}
                      className={open?.key === key ? "link active" : "link"}
                      onClick={() => setOpen(open?.key === key ? null : { key, type: s.content_types?.[name] })}
                    >
                      {name}
                    </button>
                  ))}
                </span>
              </li>
            ))}
          </ul>
          {open && <ArtifactView artifactKey={open.key} contentType={open.type} />}
        </section>
      )}
    </div>
  );
}
