// Thin client for the flowbook FastAPI app. All paths go through the /api dev proxy.

export const API = "/api";

export type Severity = "error" | "warning" | "review";

export interface Issue {
  severity: Severity;
  message: string;
  step?: string;
  rule?: string;
  row?: number;
  sheet_row?: number;
  column?: string;
  key?: Record<string, unknown> | null;
}

export interface StepResult {
  name: string;
  status: string;
  outputs: Record<string, string>;
  content_types?: Record<string, string>;
  error?: string | null;
}

export interface RunResponse {
  run_id: string;
  status: string;
  artifacts_written: string[];
  errors: string[];
  steps: StepResult[];
  warnings: string[];
  issues: Issue[];
  exit_code: number;
}

export interface Column {
  name: string;
  type: string;
  nullable: boolean;
}

export interface Table {
  kind: "flowbook.table";
  name?: string;
  columns: Column[];
  primary_key: string[];
  rows: unknown[][];
  source_rows?: number[];
}

export function isTable(v: unknown): v is Table {
  return typeof v === "object" && v !== null && (v as { kind?: unknown }).kind === "flowbook.table";
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly detail: unknown,
  ) {
    super(message);
  }
}

async function json<T>(res: Response): Promise<T> {
  const text = await res.text();
  const body = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const detail = body?.detail ?? body;
    const msg =
      typeof detail === "string" ? detail : (detail?.error ?? detail?.message ?? JSON.stringify(detail));
    throw new ApiError(msg || res.statusText, res.status, detail);
  }
  return body as T;
}

export const enc = (key: string) => key.split("/").map(encodeURIComponent).join("/");

export async function health(): Promise<boolean> {
  try {
    const r = await fetch(`${API}/health`);
    return r.ok;
  } catch {
    return false;
  }
}

export async function runPlan(plan: string, inputs: string, files: { name: string; file: File }[]) {
  const fd = new FormData();
  fd.set("plan", plan);
  if (inputs.trim()) fd.set("inputs", inputs);
  for (const f of files) fd.append(f.name, f.file, f.file.name);
  return json<RunResponse>(await fetch(`${API}/run`, { method: "POST", body: fd }));
}

export async function getArtifact(key: string): Promise<unknown> {
  const r = await json<{ key: string; value: unknown }>(await fetch(`${API}/artifacts/${enc(key)}`));
  return r.value;
}

export async function listArtifacts(prefix?: string): Promise<string[]> {
  const q = prefix ? `?prefix=${encodeURIComponent(prefix)}` : "";
  const r = await json<{ keys: string[] }>(await fetch(`${API}/artifacts${q}`));
  return r.keys;
}

export async function listSteps(): Promise<string[]> {
  const r = await json<{ ops: string[] }>(await fetch(`${API}/steps`));
  return r.ops;
}

export async function getStep(op: string): Promise<unknown> {
  return json<unknown>(await fetch(`${API}/steps/${encodeURIComponent(op)}`));
}

export const rawUrl = (key: string) => `${API}/artifacts/${enc(key)}/raw`;
export const excelUrl = (key: string) => `${API}/artifacts/${enc(key)}/as_excel`;

/** Refs (@name) a plan needs from outside: not produced by an earlier step. */
export function externalRefs(planText: string): string[] {
  let cfg: unknown;
  try {
    cfg = JSON.parse(planText);
  } catch {
    return [];
  }
  const root = (cfg as { plan?: unknown })?.plan ?? cfg;
  const steps = (root as { steps?: { name?: string; inputs?: unknown }[] })?.steps;
  if (!Array.isArray(steps)) return [];
  const stepNames = new Set(steps.map((s) => s.name).filter(Boolean) as string[]);
  const refs = new Set<string>();
  const walk = (v: unknown) => {
    if (typeof v === "string" && v.startsWith("@")) {
      const ref = v.slice(1);
      if (!stepNames.has(ref.split("/")[0])) refs.add(ref);
    } else if (Array.isArray(v)) v.forEach(walk);
    else if (v && typeof v === "object") Object.values(v).forEach(walk);
  };
  steps.forEach((s) => walk(s.inputs));
  return [...refs];
}
