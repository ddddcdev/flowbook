import type { Table } from "./api";

const MAX_ROWS = 500;

export default function TableView({ table }: { table: Table }) {
  const pk = new Set(table.primary_key);
  const rows = table.rows.slice(0, MAX_ROWS);
  return (
    <div className="table-wrap">
      <div className="muted">
        {table.name ? `${table.name} · ` : ""}
        {table.rows.length} rows × {table.columns.length} columns
        {table.rows.length > MAX_ROWS ? ` (showing first ${MAX_ROWS})` : ""}
      </div>
      <table className="grid">
        <thead>
          <tr>
            {table.source_rows && <th className="rownum">row</th>}
            {table.columns.map((c) => (
              <th key={c.name} title={`${c.type}${c.nullable ? "" : ", not null"}`}>
                {pk.has(c.name) ? "🔑 " : ""}
                {c.name}
                <span className="coltype">{c.type}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {table.source_rows && <td className="rownum">{table.source_rows[i]}</td>}
              {r.map((v, j) => (
                <td key={j} className={v === null ? "null" : ""}>
                  {v === null ? "∅" : String(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
