/**
 * Thin client for the NEXORA FastAPI backend.
 *
 * Base URL resolution:
 *   1. VITE_API_BASE (set it in Vercel → Project → Environment Variables).
 *   2. In local dev only, fall back to the FastAPI dev server.
 *   3. In a production build without VITE_API_BASE, the backend is treated
 *      as "not configured" — we never call 127.0.0.1 from a visitor's browser.
 */

import { authHeaders, handleUnauthorized } from "@/lib/auth";

const DEV_API_BASE = "http://127.0.0.1:8010";

export const API_BASE: string | null =
  (import.meta.env["VITE_API_BASE"] as string | undefined)?.replace(/\/$/, "") ||
  (import.meta.env.DEV ? DEV_API_BASE : null);

export class BackendNotConfiguredError extends Error {
  constructor() {
    super("Backend is not connected in this deployment.");
    this.name = "BackendNotConfiguredError";
  }
}

/**
 * Turn a failed request into a calm, plain-language message for the user.
 * Network failures, rate limits and server errors never show raw details;
 * messages written for users by the API (e.g. "The catalogue is empty")
 * pass through unchanged.
 */
export function friendlyError(err: unknown): string {
  const message = err instanceof Error ? err.message : String(err ?? "");
  const lower = message.toLowerCase();
  if (
    err instanceof BackendNotConfiguredError ||
    err instanceof TypeError ||
    lower.includes("failed to fetch") ||
    lower.includes("networkerror") ||
    lower.includes("load failed") ||
    lower.includes("backend not configured")
  ) {
    return "We're having trouble connecting. Please try again in a moment.";
  }
  if (lower.includes("429") || lower.includes("too many")) {
    return "Lots of requests right now. Please wait a minute and try again.";
  }
  if (/\((5\d\d)\)/.test(message) || lower.includes("busy") || lower.includes("unavailable")) {
    return "This is taking longer than usual. Please try again in a moment.";
  }
  return message || "Something went wrong. Please try again.";
}

function apiUrl(path: string): string {
  if (!API_BASE) throw new BackendNotConfiguredError();
  return `${API_BASE}${path}`;
}

/** Value returned by GET /health; used to make sure we reached NEXORA, not another app. */
const SERVICE_ID = "nexora-backend";

/**
 * Ping GET /health with a timeout. Resolves true only when the response is
 * HTTP 200 *and* identifies itself as the NEXORA backend — another local app
 * listening on the same port must never receive our uploads.
 *
 * Hosted free tiers (Render) sleep when idle and can take ~1 minute to wake,
 * so production builds wait longer per attempt (and useBackendStatus retries).
 */
export async function checkBackendHealth(
  timeoutMs = import.meta.env.DEV ? 4000 : 75000,
): Promise<boolean> {
  if (!API_BASE) return false;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE}/health`, {
      signal: controller.signal,
    });
    if (!response.ok) return false;
    const body = (await response.json()) as { service?: string };
    return body.service === SERVICE_ID;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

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
  run_id: string | null;
  succeeded: number;
  failed: number;
  skipped: number;
  delivery_csv: string;
  rows: PipelineRowResult[];
  product_count: number;
  persisted_count: number;
  persistence_error: string | null;
  status_counts: Partial<Record<"VALID" | "WARNING" | "NEEDS_REVIEW" | "INVALID", number>>;
  duration_s: number | null;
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
  const response = await fetch(apiUrl("/api/ingestion/upload"), {
    method: "POST",
    body: form,
  });
  return (await asJson(response)) as UploadResponse;
}

export async function mapColumns(columns: string[]): Promise<ColumnMapping[]> {
  const response = await fetch(apiUrl("/api/ingestion/map-columns"), {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ columns }),
  });
  const data = (await asJson(response)) as { mappings: ColumnMapping[] };
  return data.mappings;
}

export async function runPipeline(file: File, persist = true): Promise<PipelineResult> {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(apiUrl(`/api/pipeline/run?persist=${persist}`), {
    method: "POST",
    headers: authHeaders(), // required when the server has AUTH_ENABLED=true
    body: form,
  });
  handleUnauthorized(response.status);
  return (await asJson(response)) as PipelineResult;
}

export async function getProducts(limit = 50): Promise<unknown[]> {
  const response = await fetch(apiUrl(`/api/products?limit=${limit}`), { method: "GET" });
  return (await asJson(response)) as unknown[];
}

export async function getDeliveryCsv(): Promise<string> {
  const response = await fetch(apiUrl("/api/export/delivery"), {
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
