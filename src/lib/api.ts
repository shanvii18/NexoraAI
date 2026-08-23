/**
 * Thin client for the NEXORA FastAPI backend.
 *
 * All calls are best-effort: callers should catch errors and fall back to
 * local/mock behaviour so the UI never hard-fails when the backend (or its
 * integrations) are unavailable. The base URL can be overridden with
 * VITE_API_BASE (defaults to the local FastAPI dev server).
 */

export const API_BASE: string =
  (import.meta.env["VITE_API_BASE"] as string | undefined) ??
  "http://127.0.0.1:8000";

export interface IngestionProfile {
  rows: number;
  columns: number;
  column_names: string[];
  duplicate_rows: number;
  empty_columns: string[];
  preview: Record<string, unknown>[];
}

export interface UploadResponse {
  status: string;
  file: { filename: string; file_type: string; size_bytes: number };
  profile: IngestionProfile;
}

export interface ColumnMapping {
  source_column: string;
  target_field: string | null;
  mapping_type: string;
  confidence: number;
  reason: string;
}

export interface PipelineRowResult {
  row_index: number;
  status: string;
  product_id: string | null;
  validation_status: string | null;
  persisted: boolean;
  error: string | null;
}

export interface PipelineResult {
  filename: string;
  total_rows: number;
  succeeded: number;
  failed: number;
  delivery_csv: string;
  rows: PipelineRowResult[];
  product_count: number;
}

async function asJson(response: Response) {
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* ignore parse errors */
    }
    throw new Error(detail);
  }
  return response.json();
}

export async function uploadCatalogue(file: File): Promise<UploadResponse> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(`${API_BASE}/api/ingestion/upload`, {
    method: "POST",
    body: form,
  });
  return (await asJson(response)) as UploadResponse;
}

export async function mapColumns(
  columns: string[],
): Promise<ColumnMapping[]> {
  const response = await fetch(`${API_BASE}/api/ingestion/map-columns`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ columns }),
  });
  const data = (await asJson(response)) as { mappings: ColumnMapping[] };
  return data.mappings;
}

export async function runPipeline(
  file: File,
  persist = true,
): Promise<PipelineResult> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(
    `${API_BASE}/api/pipeline/run?persist=${persist}`,
    { method: "POST", body: form },
  );
  return (await asJson(response)) as PipelineResult;
}

export async function getProducts(limit = 50): Promise<unknown[]> {
  const response = await fetch(
    `${API_BASE}/api/products?limit=${limit}`,
    { method: "GET" },
  );
  return (await asJson(response)) as unknown[];
}

export async function getDeliveryCsv(): Promise<string> {
  const response = await fetch(`${API_BASE}/api/export/delivery`, {
    method: "GET",
  });
  if (!response.ok) throw new Error(`Delivery export failed (${response.status})`);
  return response.text();
}

export function downloadCsv(filename: string, csv: string): void {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
