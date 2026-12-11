import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookText, Check, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { API_BASE, friendlyError } from "@/lib/api";
import { authHeaders, handleUnauthorized } from "@/lib/auth";

/** One suggested brand merge from GET /api/vocabulary/suggestions. */
interface BrandSuggestion {
  variants: string[];
  suggested: string;
  manufacturer: string | null;
  products: number;
  counts: Record<string, number>;
  reason: string;
  pending_aliases: string[];
}

interface LabelGroup {
  canonical: string;
  variants: Record<string, number>;
  attributes: number;
}

interface Suggestions {
  products_scanned: number;
  brands: BrandSuggestion[];
  labels: LabelGroup[];
}

async function fetchSuggestions(): Promise<Suggestions> {
  if (!API_BASE) throw new Error("Backend not configured");
  const response = await fetch(`${API_BASE}/api/vocabulary/suggestions`);
  if (!response.ok) throw new Error(`Suggestions failed (${response.status})`);
  return (await response.json()) as Suggestions;
}

/**
 * Controlled vocabulary: brand spellings that probably mean the same brand.
 * Nothing is merged until a reviewer approves it; approval updates stored
 * products (each gets a warning) and applies to every future run.
 */
export function VocabularyPanel() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["vocabulary"],
    queryFn: fetchSuggestions,
    staleTime: 30_000,
  });
  const approve = useMutation({
    mutationFn: async (input: { alias: string; canonical: string }) => {
      if (!API_BASE) throw new Error("Backend not configured");
      const response = await fetch(`${API_BASE}/api/vocabulary/brands`, {
        method: "POST",
        headers: { "content-type": "application/json", ...authHeaders() },
        body: JSON.stringify(input),
      });
      handleUnauthorized(response.status);
      if (!response.ok) {
        const body = (await response.json().catch(() => ({}))) as { detail?: string };
        throw new Error(body.detail ?? `Approval failed (${response.status})`);
      }
      return (await response.json()) as { products_updated: number };
    },
    onSuccess: (result, input) => {
      toast.success(`'${input.alias}' → '${input.canonical}'`, {
        description: `${result.products_updated} stored product(s) updated; future runs use it too.`,
      });
      void client.invalidateQueries({ queryKey: ["vocabulary"] });
      void client.invalidateQueries({ queryKey: ["products"] });
    },
    onError: (err) => toast.error(`Could not approve: ${friendlyError(err)}`),
  });

  const data = query.data;
  if (query.isLoading || !data || (data.brands.length === 0 && data.labels.length === 0))
    return null;

  return (
    <section className="panel mb-6 p-5">
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl border border-hairline bg-surface-raised">
          <BookText className="h-4 w-4 text-primary" />
        </span>
        <div>
          <h2 className="text-sm font-semibold">Controlled vocabulary</h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Spellings that probably mean the same thing, found in {data.products_scanned} products.
            Brands are identity data, so nothing changes until you approve it.
          </p>
        </div>
      </div>

      {data.brands.length > 0 && (
        <ul className="mt-4 grid gap-2">
          {data.brands.map((s) => (
            <li
              key={s.variants.join("|")}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-hairline bg-surface px-3 py-2"
            >
              <div className="text-sm">
                {s.pending_aliases.map((alias) => (
                  <span key={alias} className="mr-1 font-mono text-muted-foreground line-through">
                    {alias} ({s.counts[alias] ?? 0})
                  </span>
                ))}
                <span className="mx-1 text-muted-foreground">→</span>
                <span className="font-medium">{s.suggested}</span>
                <p className="text-xs text-muted-foreground">{s.reason}</p>
              </div>
              <button
                type="button"
                disabled={approve.isPending}
                onClick={() =>
                  s.pending_aliases.forEach((alias) =>
                    approve.mutate({ alias, canonical: s.suggested }),
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3 py-1.5 text-xs text-accent-foreground disabled:opacity-50"
              >
                {approve.isPending ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <Check className="h-3 w-3" />
                )}
                Approve
              </button>
            </li>
          ))}
        </ul>
      )}

      {data.labels.length > 0 && (
        <p className="mt-4 text-xs text-muted-foreground">
          Labels standardized automatically for reporting (the original wording stays on each
          product):{" "}
          {data.labels
            .map((g) => `${Object.keys(g.variants).join(" / ")} → ${g.canonical}`)
            .join(" · ")}
        </p>
      )}
    </section>
  );
}
