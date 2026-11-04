import { useEffect, useState } from "react";
import { listArtifacts } from "./api";
import ArtifactView from "./ArtifactView";

export default function ArtifactsPanel() {
  const [prefix, setPrefix] = useState("");
  const [keys, setKeys] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const load = () =>
    listArtifacts(prefix || undefined)
      .then((k) => {
        setKeys(k);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));

  useEffect(() => {
    load();
  }, []);

  return (
    <section className="card">
      <div className="row">
        <h2>Artifacts</h2>
        <input placeholder="prefix (run id…)" value={prefix} onChange={(e) => setPrefix(e.target.value)} />
        <button onClick={load}>Reload</button>
      </div>
      {error && <div className="error">{error}</div>}
      {keys.length === 0 && !error && <div className="muted">No artifacts.</div>}
      <ul className="keys">
        {keys.map((k) => (
          <li key={k}>
            <button className={open === k ? "link active" : "link"} onClick={() => setOpen(open === k ? null : k)}>
              {k}
            </button>
          </li>
        ))}
      </ul>
      {open && <ArtifactView artifactKey={open} />}
    </section>
  );
}
