import { useEffect, useState } from "react";
import { health } from "./api";
import RunPanel from "./RunPanel";
import ArtifactsPanel from "./ArtifactsPanel";
import StepsPanel from "./StepsPanel";

type Tab = "run" | "artifacts" | "steps";

export default function App() {
  const [tab, setTab] = useState<Tab>("run");
  const [ok, setOk] = useState<boolean | null>(null);

  useEffect(() => {
    const check = () => health().then(setOk);
    check();
    const id = setInterval(check, 10000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="app">
      <header>
        <h1>flowbook</h1>
        <nav>
          {(["run", "artifacts", "steps"] as Tab[]).map((t) => (
            <button key={t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
              {t === "run" ? "Run" : t === "artifacts" ? "Artifacts" : "Steps"}
            </button>
          ))}
        </nav>
        <span className={`health ${ok === null ? "" : ok ? "ok" : "down"}`} title="API health">
          {ok === null ? "…" : ok ? "API ok" : "API down"}
        </span>
      </header>
      <main>
        {tab === "run" && <RunPanel />}
        {tab === "artifacts" && <ArtifactsPanel />}
        {tab === "steps" && <StepsPanel />}
      </main>
    </div>
  );
}
