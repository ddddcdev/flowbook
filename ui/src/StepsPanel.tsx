import { useEffect, useState } from "react";
import { getStep, listSteps } from "./api";

export default function StepsPanel() {
  const [ops, setOps] = useState<string[]>([]);
  const [filter, setFilter] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const [spec, setSpec] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listSteps()
      .then(setOps)
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!sel) return;
    setSpec(null);
    getStep(sel)
      .then(setSpec)
      .catch((e: Error) => setError(e.message));
  }, [sel]);

  const shown = ops.filter((o) => o.includes(filter));
  return (
    <section className="card steps-panel">
      <div className="row">
        <h2>Steps</h2>
        <input placeholder="filter" value={filter} onChange={(e) => setFilter(e.target.value)} />
      </div>
      {error && <div className="error">{error}</div>}
      <div className="split">
        <ul className="keys">
          {shown.map((o) => (
            <li key={o}>
              <button className={sel === o ? "link active" : "link"} onClick={() => setSel(o)}>
                {o}
              </button>
            </li>
          ))}
        </ul>
        <div>{spec ? <pre>{JSON.stringify(spec, null, 2)}</pre> : <div className="muted">Select a step.</div>}</div>
      </div>
    </section>
  );
}
