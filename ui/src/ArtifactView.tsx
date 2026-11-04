import { useEffect, useState } from "react";
import { excelUrl, getArtifact, isTable, rawUrl } from "./api";
import TableView from "./TableView";

/** Show one artifact. contentType (when known) decides between JSON preview and download. */
export default function ArtifactView({ artifactKey, contentType }: { artifactKey: string; contentType?: string }) {
  const binary = contentType === "application/octet-stream";
  const dataframe = contentType === "application/vnd.dataframe";
  const preview = !binary && !dataframe;
  const [value, setValue] = useState<unknown>(undefined);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!preview) return;
    let alive = true;
    setValue(undefined);
    setError(null);
    getArtifact(artifactKey)
      .then((v) => alive && setValue(v))
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [artifactKey, preview]);

  const fileName = artifactKey.split("/").slice(-2).join(".");
  return (
    <div className="artifact">
      <div className="artifact-head">
        <code>{artifactKey}</code>
        <a href={rawUrl(artifactKey)} download={binary ? `${fileName}.xlsx` : `${fileName}.json`}>
          download
        </a>
        {(isTable(value) || dataframe) && (
          <a href={excelUrl(artifactKey)} download={`${fileName}.xlsx`}>
            as Excel
          </a>
        )}
      </div>
      {binary && <div className="muted">binary artifact</div>}
      {dataframe && <div className="muted">DataFrame (preview via as Excel)</div>}
      {error && <div className="error">{error}</div>}
      {preview && value !== undefined && (isTable(value) ? <TableView table={value} /> : <pre>{JSON.stringify(value, null, 2)}</pre>)}
    </div>
  );
}
