/**
 * Live data layer: fetches real records from the FastAPI backend and adapts
 * them to the UI types the pages already use (see src/data/mock.ts).
 *
 * Rule: a page shows backend data whenever the backend is reachable — even
 * if that means an empty state — and falls back to clearly-badged sample
 * data only when there is no backend at all.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { API_BASE } from "@/lib/api";
import { useBackendStatus } from "@/hooks/use-backend-status";
import { authHeaders, handleUnauthorized } from "@/lib/auth";
import {
  products as sampleProducts,
  type Attribute,
  type Evidence,
  type Product,
  type ValidationStatus,
} from "@/data/mock";

// ----------------------------------------------------------------- API types

export type ApiStatus = "VALID" | "WARNING" | "NEEDS_REVIEW" | "INVALID";

export interface ApiAttribute {
  label: string | null;
  raw_value: string | null;
  value: string | null;
  normalized_value: string | null;
  uom: string | null;
  status: string | null;
  confidence: number | null;
  is_valid: boolean | null;
  validation_messages: string[];
}

export interface ApiProduct {
  product_id: string;
  run_id: string | null;
  ingested_at: string | null;
  identity: {
    manufacturer_name: string | null;
    brand_name: string | null;
    manufacturer_part_number: string | null;
    product_name: string | null;
  };
  classification: { department: string | null; classpath: string | null; unspsc: string | null };
  descriptions: { short_description: string | null; long_description: string | null };
  attributes: ApiAttribute[];
  quality: {
    confidence_score: number | null;
    validation_status: ApiStatus | null;
    human_review_required: boolean;
    missing_fields: string[];
    warnings: string[];
  };
  source: { source_file: string | null; source_row: number | null; processed_at: string | null };
  raw_source: Record<string, unknown>;
  review: {
    action: "approve" | "reject";
    note: string | null;
    previous_status: ApiStatus | null;
    corrected_fields: Record<string, string>;
    reviewed_at: string;
  } | null;
}

export interface ApiRun {
  run_id: string;
  filename: string;
  started_at: string;
  duration_s: number | null;
  total_rows: number;
  succeeded: number;
  failed: number;
  status_counts: Partial<Record<ApiStatus, number>>;
}

export interface ApiStats {
  total_products: number;
  status_counts: Record<ApiStatus, number>;
  pending_review: number;
  required_field_completion_pct: number | null;
  uom_compliance_pct: number | null;
  avg_confidence: number | null;
  avg_attributes_per_product: number | null;
  review_rate_pct: number | null;
  recent_runs: ApiRun[];
}

/** UI product plus the live-only fields some pages need. */
export interface LiveProduct extends Product {
  live?: {
    rawSource: Record<string, unknown>;
    missingFields: string[];
    warnings: string[];
    review: ApiProduct["review"];
    sourceFile: string | null;
    sourceRow: number | null;
  };
}

// ----------------------------------------------------------------- adapters

const STATUS_MAP: Record<ApiStatus, ValidationStatus> = {
  VALID: "valid",
  WARNING: "warning",
  NEEDS_REVIEW: "needs_review",
  INVALID: "invalid",
};

export function toUiStatus(status: ApiStatus | null | undefined): ValidationStatus {
  return status ? STATUS_MAP[status] : "needs_review";
}

function attributeStatus(a: ApiAttribute): ValidationStatus {
  if (a.is_valid === false) return "warning";
  if (a.status === "MISSING" || a.status === "CONFLICTING") return "needs_review";
  return "valid";
}

/** Find the supplier column whose cell contains the attribute's raw text. */
function findEvidence(a: ApiAttribute, raw: Record<string, unknown>): [string, string] | null {
  const needle = (a.raw_value ?? "").trim().toLowerCase();
  if (!needle) return null;
  for (const [column, cell] of Object.entries(raw)) {
    const text = cell == null ? "" : String(cell);
    if (text.toLowerCase().includes(needle)) return [column, text];
  }
  return null;
}

export function toUiProduct(p: ApiProduct): LiveProduct {
  const attributes: Attribute[] = p.attributes.map((a) => ({
    name: a.label ?? "Attribute",
    raw: a.raw_value ?? "—",
    normalized: a.normalized_value ?? a.value ?? "—",
    ...(a.uom ? { uom: a.uom } : {}),
    confidence: a.confidence ?? 0,
    status: attributeStatus(a),
    lov: a.is_valid !== false,
    group: "attributes",
  }));

  const sourceLabel = p.source.source_file
    ? `${p.source.source_file} · row ${p.source.source_row ?? "?"}`
    : "Supplier file";
  const evidence: Evidence[] = p.attributes.flatMap((a) => {
    const hit = findEvidence(a, p.raw_source);
    if (!hit) return [];
    return [
      {
        field: a.label ?? "Attribute",
        value: a.normalized_value ?? a.value ?? "",
        source: sourceLabel,
        snippet: `${hit[0]}: "${hit[1]}"`,
        confidence: a.confidence ?? 0,
        url: "",
      },
    ];
  });

  const id = p.identity;
  return {
    id: p.product_id,
    title:
      id.product_name ??
      p.descriptions.short_description ??
      id.manufacturer_part_number ??
      "Untitled product",
    manufacturer: id.manufacturer_name ?? "—",
    brand: id.brand_name ?? "—",
    mpn: id.manufacturer_part_number ?? "—",
    category: p.classification.classpath ?? p.classification.department ?? "Uncategorized",
    unspsc: p.classification.unspsc ?? "—",
    attributeCount: attributes.length,
    completeAttributes: p.attributes.filter((a) => a.normalized_value && a.is_valid !== false)
      .length,
    confidence: p.quality.confidence_score ?? 0,
    status: toUiStatus(p.quality.validation_status),
    updated: p.review?.reviewed_at ?? p.ingested_at ?? p.source.processed_at ?? "",
    description: p.descriptions.long_description ?? p.descriptions.short_description ?? "",
    attributes,
    evidence,
    assets: [],
    live: {
      rawSource: p.raw_source,
      missingFields: p.quality.missing_fields,
      warnings: p.quality.warnings,
      review: p.review,
      sourceFile: p.source.source_file,
      sourceRow: p.source.source_row,
    },
  };
}

// ----------------------------------------------------------------- fetchers

async function getJson<T>(path: string): Promise<T> {
  if (!API_BASE) throw new Error("Backend not configured");
  const response = await fetch(`${API_BASE}${path}`);
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export function exportUrl(
  status: "all" | "approved" | "needs_review",
  format: "csv" | "json",
): string | null {
  return API_BASE ? `${API_BASE}/api/export/delivery?status=${status}&format=${format}` : null;
}

// ----------------------------------------------------------------- hooks

export type DataSource = "live" | "sample" | "loading";

/** All products: live from the API when the backend is up, otherwise sample data. */
export function useCatalogue(): {
  products: LiveProduct[];
  source: DataSource;
  error: string | null;
} {
  const backend = useBackendStatus();
  const live = backend === "online";
  const query = useQuery({
    queryKey: ["products"],
    queryFn: async () => (await getJson<ApiProduct[]>("/api/products?limit=500")).map(toUiProduct),
    enabled: live,
  });
  if (backend === "checking" || (live && query.isPending)) {
    return { products: [], source: "loading", error: null };
  }
  if (!live) return { products: sampleProducts, source: "sample", error: null };
  return {
    products: query.data ?? [],
    source: "live",
    error: query.error ? query.error.message : null,
  };
}

/** One product by id. Sample ids (prd-…) resolve locally; others hit the API. */
export function useProduct(id: string): {
  product: LiveProduct | null;
  source: DataSource;
  error: string | null;
} {
  const backend = useBackendStatus();
  const sample = sampleProducts.find((p) => p.id === id) ?? null;
  const query = useQuery({
    queryKey: ["product", id],
    queryFn: async () =>
      toUiProduct(await getJson<ApiProduct>(`/api/products/${encodeURIComponent(id)}`)),
    enabled: !sample && backend === "online",
  });
  if (sample) return { product: sample, source: "sample", error: null };
  if (backend === "checking" || (backend === "online" && query.isPending)) {
    return { product: null, source: "loading", error: null };
  }
  if (backend !== "online") {
    return { product: null, source: "sample", error: "Backend not connected" };
  }
  return { product: query.data ?? null, source: "live", error: query.error?.message ?? null };
}

/** Dashboard statistics (live only). */
export function useStats(): { stats: ApiStats | null; source: DataSource; error: string | null } {
  const backend = useBackendStatus();
  const query = useQuery({
    queryKey: ["stats"],
    queryFn: () => getJson<ApiStats>("/api/stats"),
    enabled: backend === "online",
  });
  if (backend === "checking" || (backend === "online" && query.isPending)) {
    return { stats: null, source: "loading", error: null };
  }
  if (backend !== "online") return { stats: null, source: "sample", error: null };
  return { stats: query.data ?? null, source: "live", error: query.error?.message ?? null };
}

/** Approve or reject a product; refreshes every list that could change. */
export function useReviewMutation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (input: {
      id: string;
      action: "approve" | "reject";
      note?: string | undefined;
      corrections?: Record<string, string> | undefined;
    }) => {
      if (!API_BASE) throw new Error("Backend not configured");
      const response = await fetch(
        `${API_BASE}/api/products/${encodeURIComponent(input.id)}/review`,
        {
          method: "POST",
          headers: { "content-type": "application/json", ...authHeaders() },
          body: JSON.stringify({
            action: input.action,
            note: input.note ?? null,
            corrections: input.corrections ?? {},
          }),
        },
      );
      handleUnauthorized(response.status);
      if (!response.ok) {
        const body = (await response.json().catch(() => ({}))) as { detail?: string };
        throw new Error(body.detail ?? `Review failed (${response.status})`);
      }
      return toUiProduct((await response.json()) as ApiProduct);
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["products"] });
      void client.invalidateQueries({ queryKey: ["product"] });
      void client.invalidateQueries({ queryKey: ["stats"] });
    },
  });
}
